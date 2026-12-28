"""Score system predictions against the gold standard (complete-record evaluation).

Matching rules (fixed before any results were inspected)
--------------------------------------------------------
1. Gold records are rows with ``annotation_status == present`` in the chosen
   split. ``not_found``, ``not_disclosed_exempt`` and ``not_applicable_charity``
   rows contribute no gold records; any prediction for that document and metric
   is a false positive (reported separately as ``fp_on_non_present_status``).
2. A prediction is a complete record: metric, value, unit and ISO period end.
   Incomplete candidates are abstentions. They are not scored as false
   positives but are used for the field-level diagnostics.
3. Identical predictions (same document, metric, period end, unit and value)
   are collapsed, because the gold standard also consolidates repeated
   evidence into one record.
4. A prediction matches a gold record when the document, metric, period end
   and unit are equal and the values agree within half the precision to which
   the predicted figure was stated (``accx.schema.stated_precision``). Example:
   "1,234" in £'000 matches 1,234,000 +/- 500. Signs must agree.
5. Matching is one-to-one. Each gold record can be matched once; other
   predictions with the same key are false positives.
6. Precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = harmonic mean.
   Micro scores pool all records; macro-F1 averages the four metric F1s.
7. Uncertainty: document-level bootstrap (resample filings with replacement),
   10,000 repetitions, 95% percentile intervals, seed from configs/project.yml.
   Paired differences between systems use the same resampled documents.

Run from the repository root::

    python3 src/evaluation/score.py --split test
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from accx.schema import METRICS, stated_precision  # noqa: E402

GOLD_CSV = REPO_ROOT / "data" / "annotations" / "gold_standard_template.csv"
CONFIG = REPO_ROOT / "configs" / "project.yml"
EVAL_ROOT = REPO_ROOT / "results" / "evaluation"
SYSTEMS = ("table", "text", "fusion")
LABELS = {"table": "Table-only", "text": "Text-only", "fusion": "Fusion"}
N_BOOT = 10_000


def iso(d: str) -> str:
    d = (d or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(d, fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def seed() -> int:
    m = re.search(r"random_seed:\s*(\d+)", CONFIG.read_text(encoding="utf-8"))
    return int(m.group(1)) if m else 0


def load_gold(split: str):
    gold, status = [], {}
    docs = set()
    with GOLD_CSV.open(newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            if r["split"] != split:
                continue
            docs.add(r["document_id"])
            status[(r["document_id"], r["metric_normalized"])] = r["annotation_status"]
            if r["annotation_status"] == "present":
                gold.append({
                    "doc_id": r["document_id"], "metric": r["metric_normalized"],
                    "period_end": iso(r["period_end"]), "unit": r["unit_normalized"],
                    "value": float(r["normalized_value"]), "raw_label": r["raw_label"],
                    "raw_value": r["raw_value"],
                })
    return gold, status, sorted(docs)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def dedupe(preds: list[dict]) -> list[dict]:
    seen, out = set(), []
    for p in preds:
        k = (p["doc_id"], p["metric"], p["period_end"], p["unit"], round(p["value"], 2))
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def match(preds: list[dict], gold: list[dict]):
    """Return per-prediction and per-gold outcomes."""
    by_key = defaultdict(list)
    for i, g in enumerate(gold):
        by_key[(g["doc_id"], g["metric"], g["period_end"], g["unit"])].append(i)
    used = set()
    pred_out = []
    for p in preds:
        key = (p["doc_id"], p["metric"], p["period_end"], p["unit"])
        tol = stated_precision(p.get("raw_value", ""), int(p.get("scale", 1))) / 2
        hit = next((i for i in by_key.get(key, [])
                    if i not in used and abs(p["value"] - gold[i]["value"]) <= max(tol, 0.5)), None)
        if hit is not None:
            used.add(hit)
            pred_out.append(("tp", hit))
        else:
            pred_out.append(("fp", by_key.get(key, [None])[0]))
    return pred_out, used


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def candidate_matches_value(c: dict, g: dict) -> bool:
    """Near-miss check for diagnostics: does any reading of the number equal the gold value?"""
    nums = []
    if c.get("value") is not None:
        nums.append(c["value"])
    try:
        n = float(c.get("numeric_value") or "nan")
        nums += [n * s for s in (1, 1000, 1_000_000)]
    except ValueError:
        pass
    return any(abs(x - g["value"]) < 0.5 or abs(x - g["value"]) <= abs(g["value"]) * 1e-6 for x in nums)


def diagnose_fn(g: dict, cands: list[dict]) -> str:
    same = [c for c in cands if c["doc_id"] == g["doc_id"] and c["metric"] == g["metric"]]
    if not same:
        return "no_candidate_for_metric"
    val = [c for c in same if candidate_matches_value(c, g)]
    if val:
        c = val[0]
        if not c.get("period_end"):
            yr = c.get("period_year") or ""
            return "value_found_period_year_only" if yr == g["period_end"][:4] else "value_found_period_missing"
        if c["period_end"] != g["period_end"]:
            return "value_found_wrong_period"
        if not c.get("unit") or "scale" in c.get("missing", []):
            return "value_found_unit_or_scale_missing"
        return "value_found_other_mismatch"
    if any(c.get("period_end") == g["period_end"] for c in same):
        return "period_found_wrong_value"
    return "candidate_wrong_value_and_period"


def diagnose_fp(p: dict, outcome_gold, status: dict, gold_keys: set) -> str:
    st = status.get((p["doc_id"], p["metric"]), "")
    if st and st != "present":
        return f"fp_on_non_present_status:{st}"
    if outcome_gold is not None:
        return "wrong_value_for_gold_period"
    if (p["doc_id"], p["metric"]) in gold_keys:
        return "period_not_in_gold"
    return "metric_not_in_gold_for_document"


def score_counts(preds, gold, docs_subset=None):
    """TP/FP/FN overall and per metric, optionally restricted to documents."""
    if docs_subset is not None:
        preds = [p for p in preds if p["doc_id"] in docs_subset]
        gold = [g for g in gold if g["doc_id"] in docs_subset]
    pred_out, used = match(preds, gold)
    tp = sum(o == "tp" for o, _ in pred_out)
    return tp, len(pred_out) - tp, len(gold) - len(used)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", choices=["test", "development"], default="test")
    ap.add_argument("--version", default="v1", help="subfolder written by run_systems.py")
    ap.add_argument("--bootstrap", type=int, default=N_BOOT)
    args = ap.parse_args(argv)
    run_dir = EVAL_ROOT / args.split / args.version

    gold, status, docs = load_gold(args.split)
    gold_doc_metric = {(g["doc_id"], g["metric"]) for g in gold}
    preds = {s: dedupe(read_jsonl(run_dir / f"predictions_{s}.jsonl")) for s in SYSTEMS}
    incomplete = {s: read_jsonl(run_dir / f"incomplete_{s}.jsonl") for s in SYSTEMS}

    summary, per_metric_rows, fn_rows, fp_rows = {}, [], [], []
    for s in SYSTEMS:
        pred_out, used = match(preds[s], gold)
        tp = sum(o == "tp" for o, _ in pred_out)
        fp, fn = len(pred_out) - tp, len(gold) - len(used)
        p, r, f = prf(tp, fp, fn)
        metric_f1 = {}
        for m in METRICS:
            mt = sum(o == "tp" and preds[s][i]["metric"] == m for i, (o, _) in enumerate(pred_out))
            mp = sum(preds[s][i]["metric"] == m for i in range(len(pred_out)))
            mg = sum(g["metric"] == m for g in gold)
            mp_, mr_, mf_ = prf(mt, mp - mt, mg - mt)
            metric_f1[m] = mf_
            per_metric_rows.append({"system": s, "metric": m, "gold": mg, "predicted": mp, "tp": mt,
                                    "fp": mp - mt, "fn": mg - mt, "precision": round(mp_, 4),
                                    "recall": round(mr_, 4), "f1": round(mf_, 4)})
        all_cands = preds[s] + incomplete[s]
        fn_causes = Counter()
        for i, g in enumerate(gold):
            if i in used:
                continue
            cause = diagnose_fn(g, all_cands)
            fn_causes[cause] += 1
            fn_rows.append({"system": s, **{k: g[k] for k in ("doc_id", "metric", "period_end", "value",
                                                            "raw_label", "raw_value")}, "cause": cause})
        fp_causes = Counter()
        for (o, gi), pr in zip(pred_out, preds[s]):
            if o == "fp":
                cause = diagnose_fp(pr, gi, status, gold_doc_metric)
                fp_causes[cause.split(":")[0]] += 1
                fp_rows.append({"system": s, **{k: pr.get(k, "") for k in (
                    "doc_id", "metric", "period_end", "value", "unit", "raw_label", "raw_value",
                    "source_ref")}, "cause": cause})
        summary[s] = {
            "gold_records": len(gold), "predicted_records": len(preds[s]),
            "incomplete_candidates": len(incomplete[s]), "tp": tp, "fp": fp, "fn": fn,
            "precision": p, "recall": r, "micro_f1": f,
            "macro_f1": sum(metric_f1.values()) / len(METRICS),
            "fn_causes": dict(fn_causes.most_common()), "fp_causes": dict(fp_causes.most_common()),
        }

    # Document-level paired bootstrap.
    rng = random.Random(seed())
    per_doc = {s: {d: score_counts(preds[s], gold, {d}) for d in docs} for s in SYSTEMS}
    boots = {s: [] for s in SYSTEMS}
    for _ in range(args.bootstrap):
        sample = [rng.choice(docs) for _ in docs]
        for s in SYSTEMS:
            tp = sum(per_doc[s][d][0] for d in sample)
            fp = sum(per_doc[s][d][1] for d in sample)
            fn = sum(per_doc[s][d][2] for d in sample)
            boots[s].append(prf(tp, fp, fn)[2])

    def ci(xs):
        xs = sorted(xs)
        return xs[int(0.025 * len(xs))], xs[min(int(0.975 * len(xs)), len(xs) - 1)]

    for s in SYSTEMS:
        summary[s]["micro_f1_ci95"] = ci(boots[s])
    diffs = {}
    for a, b in (("fusion", "table"), ("fusion", "text"), ("table", "text")):
        d = [x - y for x, y in zip(boots[a], boots[b])]
        diffs[f"{a}_minus_{b}"] = {"observed": summary[a]["micro_f1"] - summary[b]["micro_f1"],
                                   "ci95": ci(d)}

    out = {"split": args.split, "version": args.version, "documents": len(docs), "bootstrap_reps": args.bootstrap,
           "seed": seed(), "systems": summary, "paired_differences": diffs,
           "gold_status_counts": dict(Counter(status.values()))}
    (run_dir / "scores.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    for name, rows in (("per_metric.csv", per_metric_rows), ("false_negatives.csv", fn_rows),
                       ("false_positives.csv", fp_rows)):
        with (run_dir / name).open("w", newline="", encoding="utf-8") as fh:
            if rows:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)

    # Markdown summary for the report.
    L = [f"# Evaluation results - {args.split} split, {args.version}", "",
         f"- Filings: {len(docs)}; gold records (present): {len(gold)}",
         f"- Gold statuses (document x metric): {dict(Counter(status.values()))}",
         f"- Bootstrap: {args.bootstrap} document-level resamples, seed {seed()}", "",
         "## Complete-record results", "",
         "| System | Gold | Predicted | TP | FP | FN | Precision | Recall | Micro-F1 | 95% CI | Macro-F1 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in SYSTEMS:
        x = summary[s]
        lo, hi = x["micro_f1_ci95"]
        L.append(f"| {LABELS[s]} | {x['gold_records']} | {x['predicted_records']} | {x['tp']} | {x['fp']} | "
                 f"{x['fn']} | {x['precision']:.3f} | {x['recall']:.3f} | {x['micro_f1']:.3f} | "
                 f"[{lo:.3f}, {hi:.3f}] | {x['macro_f1']:.3f} |")
    L += ["", "## Paired differences in micro-F1", "", "| Comparison | Observed | 95% CI |", "|---|---|---|"]
    for k, v in diffs.items():
        L.append(f"| {k.replace('_', ' ')} | {v['observed']:+.3f} | [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}] |")
    L += ["", "## Per-metric F1", "", "| Metric | Gold | " + " | ".join(LABELS[s] for s in SYSTEMS) + " |",
          "|---|---|" + "---|" * len(SYSTEMS)]
    for m in METRICS:
        row = {r["system"]: r for r in per_metric_rows if r["metric"] == m}
        L.append(f"| {m} | {row['table']['gold']} | " + " | ".join(
            f"{row[s]['f1']:.3f} ({row[s]['tp']}/{row[s]['predicted']})" for s in SYSTEMS) + " |")
    L += ["", "Cells show F1 (TP / predicted).", "", "## Why gold records were missed (false negatives)", "",
          "| Cause | " + " | ".join(LABELS[s] for s in SYSTEMS) + " |", "|---|" + "---|" * len(SYSTEMS)]
    causes = sorted({c for s in SYSTEMS for c in summary[s]["fn_causes"]})
    for c in causes:
        L.append(f"| {c} | " + " | ".join(str(summary[s]["fn_causes"].get(c, 0)) for s in SYSTEMS) + " |")
    L += ["", "## False-positive causes", "", "| Cause | " + " | ".join(LABELS[s] for s in SYSTEMS) + " |",
          "|---|" + "---|" * len(SYSTEMS)]
    causes = sorted({c for s in SYSTEMS for c in summary[s]["fp_causes"]})
    for c in causes:
        L.append(f"| {c} | " + " | ".join(str(summary[s]["fp_causes"].get(c, 0)) for s in SYSTEMS) + " |")
    L += ["", "## Candidates withheld as incomplete (abstentions)", "",
          "| System | Incomplete candidates |", "|---|---|"]
    L += [f"| {LABELS[s]} | {summary[s]['incomplete_candidates']} |" for s in SYSTEMS]
    (run_dir / "results_summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
