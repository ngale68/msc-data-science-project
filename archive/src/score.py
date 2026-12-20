#!/usr/bin/env python3
"""Score a predictions JSONL file against the gold standard.

Commit this file before the first test-set run and do not change it after.
The report records the git commit and SHA-256 of this file so an examiner
can check that.

Matching rules (complete-record scoring)
----------------------------------------
A prediction is a true positive when all of the following hold:
  1. Same key: (document_id, metric, period_end).
  2. Same unit (GBP).
  3. Same sign. A sign flip is always wrong, even within tolerance.
  4. |pred - gold| <= max(abs_tol, 0.5 * stated precision of the prediction).
     Stated precision comes from the prediction's raw_value and scale, so
     "£6.98m" may be up to £5,000 away from the gold figure and "16,937,774"
     may be up to abs_tol away. Use --strict to switch the precision
     allowance off for a sensitivity check.
Only gold rows with annotation_status == "present" are positives. A
prediction on a row marked not_found / not_disclosed_exempt /
not_applicable_charity is a false positive, and the report breaks these out
by status for the explained-absence analysis (RQ2).
A wrong value at the right key counts as one FP and one FN.
If a system emits the same key more than once, the highest-confidence
prediction is scored and the rest are false positives ("duplicate").

Outputs (in --out-dir)
----------------------
  report.json   all scores, config, file hashes
  records.csv   one row per TP / FP / FN with an error type (error analysis)
  per_doc.csv   tp / fp / fn per document and metric (paired bootstrap)

Usage
-----
  python score.py --gold data/gold/gold_standard.csv \
                  --pred results/dev/table.jsonl --out-dir results/dev/score_table
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from accx.schema import METRICS, Candidate, read_jsonl  # noqa: E402

SCORER_VERSION = "1.0"
ABSENCE_STATUSES = ("not_found", "not_disclosed_exempt", "not_applicable_charity")
VALID_STATUSES = ("present",) + ABSENCE_STATUSES


# --------------------------------------------------------------------------
# Gold standard
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class GoldRecord:
    doc_id: str
    metric: str
    period_end: str
    value: float
    unit: str


def gold_date_to_iso(s: str) -> str:
    s = s.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"unrecognised gold date {s!r}")


def load_gold(path: Path, split: str):
    """Return (documents in split, positives by key, absence statuses by (doc, metric))."""
    docs: set[str] = set()
    positives: dict[tuple, GoldRecord] = {}
    absences: dict[tuple, str] = {}
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for lineno, row in enumerate(csv.DictReader(fh), 2):
            if row["split"].strip() != split:
                continue
            doc = row["document_id"].strip()
            metric = row["metric_normalized"].strip()
            status = row["annotation_status"].strip()
            docs.add(doc)
            if metric not in METRICS:
                raise ValueError(f"gold line {lineno}: unknown metric {metric!r}")
            if status not in VALID_STATUSES:
                raise ValueError(f"gold line {lineno}: unknown status {status!r}")
            if status != "present":
                absences[(doc, metric)] = status
                continue
            if not row["normalized_value"].strip() or not row["period_end"].strip():
                raise ValueError(f"gold line {lineno}: present row without value or period_end")
            rec = GoldRecord(
                doc_id=doc,
                metric=metric,
                period_end=gold_date_to_iso(row["period_end"]),
                value=float(row["normalized_value"].replace(",", "")),
                unit=row["unit_normalized"].strip() or "GBP",
            )
            k = (rec.doc_id, rec.metric, rec.period_end)
            if k in positives:
                raise ValueError(f"gold line {lineno}: duplicate gold key {k}")
            positives[k] = rec
    if not docs:
        raise ValueError(f"no gold rows with split == {split!r}")
    return docs, positives, absences


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------
def tolerance(pred: Candidate, abs_tol: float, strict: bool) -> float:
    return abs_tol if strict else max(abs_tol, 0.5 * pred.precision)


def classify_value_error(pred: Candidate, gold: GoldRecord, tol: float) -> str | None:
    """None if the value matches, otherwise an error type for error analysis."""
    if pred.unit != gold.unit:
        return "wrong_unit"
    if gold.value != 0 and (pred.value > 0) != (gold.value > 0) and pred.value != 0:
        if abs(abs(pred.value) - abs(gold.value)) <= tol:
            return "sign_error"
    if abs(pred.value - gold.value) <= tol:
        return None
    if gold.value != 0:
        ratio = abs(pred.value / gold.value)
        for factor in (1e3, 1e6, 1e-3, 1e-6):
            if abs(ratio - factor) / factor < 0.01:
                return "scale_error"
    return "wrong_value"


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f}


def score(docs, positives, absences, preds, abs_tol: float, strict: bool):
    records: list[dict] = []
    out_of_split = 0

    # Keep predictions for documents in this split only.
    by_key: dict[tuple, list[Candidate]] = defaultdict(list)
    for c in preds:
        if c.doc_id not in docs:
            out_of_split += 1
            continue
        by_key[c.key()].append(c)

    gold_periods: dict[tuple, set[str]] = defaultdict(set)
    for (d, m, p) in positives:
        gold_periods[(d, m)].add(p)

    matched_gold: set[tuple] = set()
    gold_error: dict[tuple, str] = {}
    field_counts = Counter()

    def rec(outcome, key, err, pred=None, gold=None):
        records.append({
            "doc_id": key[0], "metric": key[1], "period_end": key[2],
            "outcome": outcome, "error_type": err or "",
            "gold_value": "" if gold is None else gold.value,
            "pred_value": "" if pred is None else pred.value,
            "source": "" if pred is None else pred.source,
            "confidence": "" if pred is None else pred.confidence,
            "flags": "" if pred is None else ";".join(pred.flags),
            "section": "" if pred is None else pred.section,
            "source_ref": "" if pred is None else pred.source_ref,
            "evidence": "" if pred is None else pred.evidence[:300],
        })

    for key, cands in sorted(by_key.items()):
        cands = sorted(cands, key=lambda c: -c.confidence)
        primary, dups = cands[0], cands[1:]
        for d in dups:
            rec("FP", key, "duplicate", pred=d)

        dm = key[:2]
        gold = positives.get(key)

        # Field-level counts (only where the document/metric has gold values).
        if gold_periods.get(dm):
            field_counts["period_total"] += 1
            field_counts["period_correct"] += key[2] in gold_periods[dm]

        if gold is not None:
            tol = tolerance(primary, abs_tol, strict)
            err = classify_value_error(primary, gold, tol)
            field_counts["value_total"] += 1
            field_counts["value_correct"] += err is None
            field_counts["unit_total"] += 1
            field_counts["unit_correct"] += primary.unit == gold.unit
            field_counts["sign_total"] += 1
            field_counts["sign_correct"] += err != "sign_error"
            if err is None:
                rec("TP", key, None, pred=primary, gold=gold)
                matched_gold.add(key)
            else:
                rec("FP", key, err, pred=primary, gold=gold)
                gold_error[key] = err
        elif gold_periods.get(dm):
            rec("FP", key, "wrong_period", pred=primary)
            # Blame the nearest gold period that has no prediction of its own,
            # so a separately missed prior-year value stays "missed".
            free = [p for p in gold_periods[dm]
                    if (dm[0], dm[1], p) not in by_key and (dm[0], dm[1], p) not in gold_error]
            if free:
                pd = datetime.fromisoformat(key[2])
                near = min(free, key=lambda p: abs((datetime.fromisoformat(p) - pd).days))
                gold_error[(dm[0], dm[1], near)] = "wrong_period"
        elif dm in absences:
            rec("FP", key, f"predicted_on_{absences[dm]}", pred=primary)
        else:
            rec("FP", key, "no_gold_row", pred=primary)

    for key, gold in sorted(positives.items()):
        if key not in matched_gold:
            rec("FN", key, gold_error.get(key, "missed"), gold=gold)

    # ---- aggregate -------------------------------------------------------
    def counts(rows):
        c = Counter(r["outcome"] for r in rows)
        return prf(c["TP"], c["FP"], c["FN"])

    micro = counts(records)
    per_metric = {m: counts([r for r in records if r["metric"] == m]) for m in METRICS}
    scored_metrics = [m for m in METRICS
                      if per_metric[m]["tp"] + per_metric[m]["fp"] + per_metric[m]["fn"] > 0]
    macro_f1 = (sum(per_metric[m]["f1"] for m in scored_metrics) / len(scored_metrics)
                if scored_metrics else 0.0)

    per_field = {}
    for f in ("period", "value", "unit", "sign"):
        tot = field_counts[f"{f}_total"]
        per_field[f] = {"correct": field_counts[f"{f}_correct"], "total": tot,
                        "accuracy": field_counts[f"{f}_correct"] / tot if tot else 0.0}

    error_types = Counter(r["error_type"] for r in records if r["outcome"] != "TP")
    absence_fps = {s: error_types.get(f"predicted_on_{s}", 0) for s in ABSENCE_STATUSES}

    per_doc = []
    for d in sorted(docs):
        for m in METRICS:
            c = Counter(r["outcome"] for r in records if r["doc_id"] == d and r["metric"] == m)
            per_doc.append({"doc_id": d, "metric": m, "tp": c["TP"], "fp": c["FP"], "fn": c["FN"]})

    summary = {
        "micro": micro,
        "macro_f1_over_metrics": macro_f1,
        "per_metric": per_metric,
        "per_field": per_field,
        "error_types": dict(sorted(error_types.items())),
        "false_positives_on_absence_rows": absence_fps,
        "n_documents": len(docs),
        "n_gold_positives": len(positives),
        "n_predictions_scored": sum(len(v) for v in by_key.values()),
        "n_predictions_out_of_split": out_of_split,
    }
    return summary, records, per_doc


# --------------------------------------------------------------------------
# Provenance and test-set guard
# --------------------------------------------------------------------------
def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parent, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def guard_test_split(allow: bool) -> None:
    if not allow:
        sys.exit("Refusing to score the test split without --allow-test. "
                 "Freeze the systems and commit score.py first.")
    me = Path(__file__).resolve()
    if not git("rev-parse", "HEAD"):
        sys.exit("Test scoring needs score.py inside a git repository.")
    if git("status", "--porcelain", "--", str(me)):
        sys.exit("score.py has uncommitted changes. Commit it before scoring the test split.")


# --------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--gold", required=True, type=Path)
    ap.add_argument("--pred", required=True, type=Path)
    ap.add_argument("--split", default="development", choices=["development", "test"])
    ap.add_argument("--abs-tol", type=float, default=1.0,
                    help="absolute tolerance in pounds (default 1.0)")
    ap.add_argument("--strict", action="store_true",
                    help="ignore stated precision; use --abs-tol only")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args(argv)

    if a.split == "test":
        guard_test_split(a.allow_test)

    docs, positives, absences = load_gold(a.gold, a.split)
    preds = list(read_jsonl(a.pred))
    summary, records, per_doc = score(docs, positives, absences, preds, a.abs_tol, a.strict)

    me = Path(__file__).resolve()
    report = {
        "scorer_version": SCORER_VERSION,
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "config": {"split": a.split, "abs_tol": a.abs_tol, "strict": a.strict},
        "files": {
            "gold": {"path": str(a.gold), "sha256": sha256(a.gold)},
            "pred": {"path": str(a.pred), "sha256": sha256(a.pred)},
            "score_py": {"sha256": sha256(me),
                         "git_commit": git("log", "-1", "--format=%H", "--", str(me))},
        },
        **summary,
    }

    a.out_dir.mkdir(parents=True, exist_ok=True)
    (a.out_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, rows in (("records.csv", records), ("per_doc.csv", per_doc)):
        with (a.out_dir / name).open("w", newline="", encoding="utf-8") as fh:
            if rows:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)

    m = summary["micro"]
    print(f"split={a.split}  docs={summary['n_documents']}  gold={summary['n_gold_positives']}  "
          f"preds={summary['n_predictions_scored']}  (ignored out-of-split: "
          f"{summary['n_predictions_out_of_split']})")
    print(f"micro  P={m['precision']:.3f}  R={m['recall']:.3f}  F1={m['f1']:.3f}  "
          f"(TP={m['tp']} FP={m['fp']} FN={m['fn']})")
    print(f"macro-F1 over metrics = {summary['macro_f1_over_metrics']:.3f}")
    for k, v in summary["per_metric"].items():
        print(f"  {k:<40} P={v['precision']:.3f} R={v['recall']:.3f} F1={v['f1']:.3f}")
    print("per field:", {k: round(v["accuracy"], 3) for k, v in summary["per_field"].items()})
    print("error types:", summary["error_types"])
    print(f"wrote {a.out_dir}/report.json, records.csv, per_doc.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
