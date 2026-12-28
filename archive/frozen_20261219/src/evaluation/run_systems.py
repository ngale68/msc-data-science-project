"""Run the table-only, text-only and fusion systems on one gold-standard split.

For every filing in the chosen split of ``data/annotations/gold_standard_template.csv``
the script runs ``src/extract_financial_metrics.py`` (unchanged) and writes:

* ``results/evaluation/<split>/raw/<document_id>.json`` - full extractor output.
* ``results/evaluation/<split>/predictions_<system>.jsonl`` - complete records
  only, one per line, using the field names of ``accx.schema.Candidate``.
* ``results/evaluation/<split>/incomplete_<system>.jsonl`` - candidates that
  lack a period end date, unit or scale. These are abstentions, not
  predictions, and are kept only for the error analysis.

A complete record has a metric, a value with known scale, a unit and an ISO
period end date. The prediction systems never read XBRL tags: the extractor
removes ``ix:header``/``ix:hidden`` and hidden content before parsing.

Run from the repository root::

    python3 src/evaluation/run_systems.py --split development --version v1
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from accx.schema import KNOWN_FLAGS, SCALES, Candidate  # noqa: E402
import extract_financial_metrics as v0  # noqa: E402
import extract_financial_metrics_v1 as v1  # noqa: E402

EXTRACTORS = {"v0": v0.extract, "v1": v1.extract}

GOLD_CSV = REPO_ROOT / "data" / "annotations" / "gold_standard_template.csv"
FILINGS_DIR = REPO_ROOT / "data" / "annotations" / "Gold Standard Sample"
OUT_ROOT = REPO_ROOT / "results" / "evaluation"

SYSTEMS = {"table": "table_only", "text": "text_only", "fusion": "fusion"}
FUSION_FLAGS = {"agreement": "agreed", "conflict": "conflict"}


def split_documents(split: str) -> list[str]:
    with GOLD_CSV.open(newline="", encoding="utf-8-sig") as fh:
        return sorted({r["document_id"] for r in csv.DictReader(fh) if r["split"] == split})


def infer_scale(rec: dict) -> int | None:
    try:
        num, norm = Decimal(rec["numeric_value"]), Decimal(rec["normalized_value"])
    except (InvalidOperation, KeyError, TypeError):
        return None
    if num == 0:
        return 1
    ratio = abs(norm / num)
    return int(ratio) if ratio in SCALES else None


def to_record(rec: dict, system: str) -> tuple[dict, bool, str]:
    """Return (record, is_complete, reason_if_incomplete)."""
    scale = infer_scale(rec) if rec.get("scale_known") else None
    out = {
        "doc_id": rec["document_id"],
        "metric": rec["metric_normalized"],
        "period_end": rec.get("period_end") or "",
        "value": float(rec["normalized_value"]) if rec.get("normalized_value") else None,
        "source": system,
        "unit": rec.get("unit_normalized") or "",
        "period_type": rec.get("period_type"),
        "raw_label": rec.get("raw_label", ""),
        "raw_value": rec.get("raw_value", ""),
        "scale": scale or 1,
        "section": rec.get("source_type", ""),
        "source_ref": rec.get("source_reference", ""),
        "evidence": (rec.get("evidence_quote") or "")[:300],
        "confidence": 1.0,
        "flags": [f for f in rec.get("flags", []) if f in KNOWN_FLAGS],
    }
    if system == "fusion" and not rec.get("flags"):
        status = FUSION_FLAGS.get(rec.get("fusion_status", ""))
        if status:
            out["flags"].append(status)
        if any("unit supplied" in r for r in rec.get("fusion_reasons", [])):
            out["flags"].append("unit_from_text")
    missing = [name for name, ok in (
        ("period_end", out["period_end"]),
        ("unit", out["unit"]),
        ("scale", rec.get("scale_known") and scale),
        ("value", out["value"] is not None),
    ) if not ok]
    if missing:
        # Keep enough to diagnose near misses (value right but period missing, etc.).
        out["numeric_value"] = rec.get("numeric_value", "")
        out["period_year"] = rec.get("period_year", "")
        out["missing"] = missing
        return out, False, "missing_" + "+".join(missing)
    if out["unit"] == "GBP":
        Candidate.from_dict({k: v for k, v in out.items()})  # schema validation
    return out, True, ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", choices=["test", "development"], default="test")
    ap.add_argument("--version", choices=sorted(EXTRACTORS), default="v1")
    args = ap.parse_args(argv)
    extract = EXTRACTORS[args.version]

    docs = split_documents(args.split)
    out_dir = OUT_ROOT / args.split / args.version
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)
    complete = {s: [] for s in SYSTEMS}
    incomplete = {s: [] for s in SYSTEMS}
    reasons = {s: Counter() for s in SYSTEMS}
    failures = []

    for doc in docs:
        path = FILINGS_DIR / f"{doc}.html"
        try:
            result = extract(path.read_bytes(), doc)
        except Exception as exc:  # a failed parse yields no records (counts against recall)
            failures.append(f"{doc}: {type(exc).__name__}: {exc}")
            continue
        (out_dir / "raw" / f"{doc}.json").write_text(
            json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
        for system, key in SYSTEMS.items():
            for rec in result[key]:
                record, ok, why = to_record(rec, system)
                (complete if ok else incomplete)[system].append(record)
                reasons[system][why or "complete"] += 1

    for system in SYSTEMS:
        for name, rows in (("predictions", complete[system]), ("incomplete", incomplete[system])):
            with (out_dir / f"{name}_{system}.jsonl").open("w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {
        "split": args.split, "version": args.version, "documents": len(docs), "extraction_failures": failures,
        "candidate_counts": {s: dict(reasons[s]) for s in SYSTEMS},
    }
    (out_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"{args.split} {args.version}: {len(docs)} filings, {len(failures)} extraction failures")
    for s in SYSTEMS:
        print(f"  {s:6s} complete={len(complete[s]):4d} incomplete={len(incomplete[s]):4d}  {dict(reasons[s])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
