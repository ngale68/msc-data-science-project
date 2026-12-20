"""Draw the gold-standard sample from the discovery corpus (seeded, reproducible).

Design
------
Sampling frame : all filings in data/discovery/Discovery Corpus that pass the
                 automated audit (parseable, reporting period identifiable).
Strata         : filing structure x reporting year, as corpus_selection.md
                 specifies. Structure comes from filing_structure_signal in
                 results/feasibility/discovery_corpus_audit.csv; the two small
                 groups (partial income statement, no strong rows) are merged
                 into "other" so that no stratum is too small to sample.
Allocation     : proportional to stratum size, largest-remainder rounding.
Within stratum : systematic sampling with a seeded random start, after sorting
                 by filing day (bulk-data date) and a seeded shuffle within day.
                 This spreads the sample over the 22 filing days.
Split          : 40 development / 60 test, allocated proportionally within each
                 structure stratum, seeded. Each company appears once in the
                 corpus, so no company can cross the split.
Reserves       : for each stratum, the next filings in the systematic order,
                 to replace a selected filing only for a documented reason.

Outputs
-------
data/annotations/gold_sample_selection.csv
data/annotations/gold_sample_reserves.csv
data/annotations/test_set_manifest.txt (+ its SHA-256 printed and saved)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = 20260921  # configs/project.yml random_seed
AUDIT = ROOT / "results/feasibility/discovery_corpus_audit.csv"
CORPUS = ROOT / "data/discovery/Discovery Corpus"
RAW = ROOT / "data/raw"
OUT = ROOT / "data/annotations"
PREVIOUS_GOLD = ROOT / "data/annotations/Gold Standard Sample"

STRUCTURE = {
    "turnover_and_pbt_rows_detected": "income_statement",
    "balance_sheet_metric_rows_only": "balance_sheet_only",
    "partial_income_statement_rows_detected": "other",
    "no_strong_target_metric_rows_detected": "other",
}


def largest_remainder(sizes: dict, total: int) -> dict:
    n = sum(sizes.values())
    quotas = {k: total * v / n for k, v in sizes.items()}
    alloc = {k: math.floor(q) for k, q in quotas.items()}
    for k in sorted(quotas, key=lambda k: (-(quotas[k] - alloc[k]), k))[: total - sum(alloc.values())]:
        alloc[k] += 1
    return alloc


def filing_day(filename: str) -> str:
    for d in sorted(RAW.glob("Accounts_Bulk_Data-*")):
        if d.is_dir() and (d / filename).exists():
            return d.name.replace("Accounts_Bulk_Data-", "")
    return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--n-dev", type=int, default=40)
    ap.add_argument("--reserves", type=int, default=3, help="reserves per stratum")
    ap.add_argument("--seed", type=int, default=SEED)
    a = ap.parse_args()
    rng = random.Random(a.seed)

    with AUDIT.open(encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh)
                if r["filename_parse_valid"] == "TRUE" and r["reporting_period_identifiable"] == "TRUE"
                and (CORPUS / r["filename"]).exists()]
    for r in rows:
        r["structure"] = STRUCTURE[r["filing_structure_signal"]]
        r["stratum"] = f"{r['structure']}|{r['reporting_year']}"
        r["filing_day"] = filing_day(r["filename"])

    strata = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["filename"]):
        strata[r["stratum"]].append(r)
    alloc = largest_remainder({k: len(v) for k, v in strata.items()}, a.n)

    selected, reserves = [], []
    for k in sorted(strata):
        members = strata[k]
        by_day = defaultdict(list)
        for r in members:
            by_day[r["filing_day"]].append(r)
        ordered = []
        for day in sorted(by_day):
            grp = by_day[day][:]
            rng.shuffle(grp)
            ordered += grp
        n_k = alloc[k]
        step = len(ordered) / n_k
        start = rng.random() * step
        idx = [int(start + i * step) for i in range(n_k)]
        selected += [ordered[i] for i in idx]
        rest = [r for i, r in enumerate(ordered) if i not in set(idx)]
        rng.shuffle(rest)
        for j, r in enumerate(rest[: a.reserves], 1):
            reserves.append({**r, "reserve_rank": j})

    # Split: proportional by structure stratum.
    by_struct = defaultdict(list)
    for r in selected:
        by_struct[r["structure"]].append(r)
    dev_alloc = largest_remainder({k: len(v) for k, v in by_struct.items()}, a.n_dev)
    for k in sorted(by_struct):
        grp = sorted(by_struct[k], key=lambda r: r["filename"])
        rng.shuffle(grp)
        for i, r in enumerate(grp):
            r["split"] = "development" if i < dev_alloc[k] else "test"

    selected.sort(key=lambda r: (r["split"] != "development", r["filing_day"], r["filename"]))
    for i, r in enumerate(selected, 1):
        r["sample_number"] = i
        r["previously_annotated"] = "yes" if (PREVIOUS_GOLD / r["filename"]).exists() else "no"

    cols = ["sample_number", "filename", "company_number", "split", "stratum", "structure",
            "reporting_year", "filing_day", "previously_annotated", "filing_structure_signal",
            "automated_screening_status", "sha256"]
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "gold_sample_selection.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader(); w.writerows(selected)
    with (OUT / "gold_sample_reserves.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["stratum", "reserve_rank", "filename", "company_number",
                                           "filing_day", "sha256"], extrasaction="ignore")
        w.writeheader(); w.writerows(reserves)

    test = sorted(f"{r['filename']} {r['sha256']}" for r in selected if r["split"] == "test")
    manifest = "\n".join(test) + "\n"
    (OUT / "test_set_manifest.txt").write_text(manifest, encoding="utf-8")
    digest = hashlib.sha256(manifest.encode()).hexdigest()
    (OUT / "test_set_manifest.sha256").write_text(digest + "  test_set_manifest.txt\n")

    print("seed", a.seed, "| frame", len(rows), "| allocation", dict(sorted(alloc.items())))
    print("split", Counter(r["split"] for r in selected))
    print("split x structure", sorted(Counter((r["split"], r["structure"]) for r in selected).items()))
    print("previously annotated", Counter(r["previously_annotated"] for r in selected))
    print("days covered", len({r["filing_day"] for r in selected}),
          "per-day counts", sorted(Counter(r["filing_day"] for r in selected).values()))
    print("test manifest sha256", digest)


if __name__ == "__main__":
    main()
