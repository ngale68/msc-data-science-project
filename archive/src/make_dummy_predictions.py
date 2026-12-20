#!/usr/bin/env python3
"""Build a dummy predictions JSONL from the DEVELOPMENT gold, with planted errors.

Use it to check that score.py counts what you expect before any real system
exists. It reads development rows only and never touches the test split.

Each present gold row is turned into one of:
  correct         exact table value
  text_rounded    narrative-style "£6.98m" (should still be a TP)
  missed          no prediction (FN)
  scale_error     value x 1000 (FP + FN)
  sign_error      sign flipped (FP + FN)
  wrong_period    period_end moved by one day (FP + FN)
  duplicate       correct, plus a lower-confidence second copy (TP + FP)
Plus a few spurious predictions on not_found rows (FP).

The planted counts are written to <out>.expected.json so you can compare them
with the score.py report.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from accx.schema import Candidate, write_jsonl  # noqa: E402
from score import gold_date_to_iso  # noqa: E402

PLAN = [("correct", 0.60), ("text_rounded", 0.10), ("missed", 0.08), ("scale_error", 0.06),
        ("sign_error", 0.04), ("wrong_period", 0.06), ("duplicate", 0.06)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=20260921)
    ap.add_argument("--spurious-rate", type=float, default=0.10,
                    help="share of not_found rows that get a spurious prediction")
    a = ap.parse_args(argv)

    rng = random.Random(a.seed)
    kinds, weights = zip(*PLAN)
    out, planted = [], Counter()

    with a.gold.open(encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["split"].strip() == "development"]

    for r in rows:
        doc, metric, status = r["document_id"].strip(), r["metric_normalized"].strip(), r["annotation_status"].strip()
        if status == "not_found":
            if rng.random() < a.spurious_rate and r["period_end"].strip():
                out.append(Candidate(doc, metric, gold_date_to_iso(r["period_end"]), 12345.0,
                                     "table", raw_value="12,345", evidence="dummy spurious"))
                planted["spurious_on_not_found"] += 1
            continue
        if status != "present":
            continue

        pe = gold_date_to_iso(r["period_end"])
        v = float(r["normalized_value"].replace(",", ""))
        raw = r["raw_value"].strip() or f"{abs(v):,.0f}"
        kind = rng.choices(kinds, weights)[0]
        planted[kind] += 1
        base = dict(doc_id=doc, metric=metric, period_end=pe, source="table",
                    raw_label=r["raw_label"], raw_value=raw, evidence="dummy")

        if kind == "missed":
            continue
        if kind == "correct":
            out.append(Candidate(value=v, **base))
        elif kind == "text_rounded":
            m = round(v / 1e6, 2)
            base.update(source="text", raw_value=f"{abs(m):.2f}", scale=1_000_000)
            out.append(Candidate(value=m * 1e6, **base))
        elif kind == "scale_error":
            out.append(Candidate(value=v * 1000, **base))
        elif kind == "sign_error":
            out.append(Candidate(value=-v if v else 1.0, **base))
        elif kind == "wrong_period":
            base["period_end"] = (date.fromisoformat(pe) + timedelta(days=1)).isoformat()
            out.append(Candidate(value=v, **base))
        elif kind == "duplicate":
            out.append(Candidate(value=v, confidence=0.9, **base))
            out.append(Candidate(value=v + 500, confidence=0.4, **base))

    n = write_jsonl(a.out, out)
    a.out.with_suffix(".expected.json").write_text(json.dumps(planted, indent=2))
    print(f"wrote {n} dummy predictions to {a.out}")
    print("planted:", dict(planted))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
