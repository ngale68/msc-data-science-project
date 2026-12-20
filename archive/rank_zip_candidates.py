"""Rank archived Companies House HTML filings by uncompressed size.

Only ZIP directory metadata is read. Filing payloads are not extracted or parsed.
"""

import argparse
import csv
import re
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "data/raw/Accounts_Bulk_Data-2026-09-11.zip"
RESULTS_DIR = ROOT / "results/feasibility"
FILENAME_PATTERN = re.compile(
    r"Prod\d+_\d+_(?P<company>\w+)_(?P<period>\d{8})\.html$"
)
FIELDS = [
    "rank", "filename", "archive_path", "company_number", "filename_period",
    "uncompressed_size_bytes", "compressed_size_bytes", "compression_ratio",
]


def read_screened_companies():
    companies = set()
    for path in RESULTS_DIR.glob("batch_*_screening.csv"):
        with path.open(newline="", encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                if row.get("company_number"):
                    companies.add(row["company_number"].strip())
                elif row.get("filename"):
                    match = FILENAME_PATTERN.fullmatch(Path(row["filename"]).name)
                    if match:
                        companies.add(match.group("company"))
    return companies


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shortlist-size", type=int, default=50)
    parser.add_argument(
        "--ranked-output", type=Path,
        default=RESULTS_DIR / "size_ranked_candidates.csv",
    )
    parser.add_argument(
        "--shortlist-output", type=Path,
        default=RESULTS_DIR / "size_ranked_shortlist.csv",
    )
    args = parser.parse_args()
    if args.shortlist_size < 1:
        raise SystemExit("--shortlist-size must be at least 1")
    if not ARCHIVE.is_file():
        raise SystemExit(f"Archive not found: {ARCHIVE}")
    for output in (args.ranked_output, args.shortlist_output):
        if output.exists():
            raise SystemExit(f"Refusing to overwrite existing output: {output}")

    screened = read_screened_companies()
    entries = []
    all_dates = Counter()
    with zipfile.ZipFile(ARCHIVE) as archive:
        for info in archive.infolist():
            match = FILENAME_PATTERN.fullmatch(Path(info.filename).name)
            if not match:
                continue
            company = match.group("company")
            period = match.group("period")
            all_dates[period] += 1
            if company in screened:
                continue
            entries.append({
                "filename": Path(info.filename).name,
                "archive_path": info.filename,
                "company_number": company,
                "filename_period": period,
                "uncompressed_size_bytes": info.file_size,
                "compressed_size_bytes": info.compress_size,
                "compression_ratio": round(info.file_size / info.compress_size, 3)
                if info.compress_size else "",
            })

    # Keep the largest filing for each company to make the manual shortlist
    # company-diverse, then rank by uncompressed HTML size (largest first).
    largest_by_company = {}
    for entry in entries:
        prior = largest_by_company.get(entry["company_number"])
        if prior is None or entry["uncompressed_size_bytes"] > prior["uncompressed_size_bytes"]:
            largest_by_company[entry["company_number"]] = entry
    ranked = sorted(
        largest_by_company.values(),
        key=lambda row: (-row["uncompressed_size_bytes"], row["filename"]),
    )
    for index, row in enumerate(ranked, start=1):
        row["rank"] = index
    shortlist = ranked[:args.shortlist_size]
    for output, rows in ((args.ranked_output, ranked), (args.shortlist_output, shortlist)):
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)

    dates = [datetime.strptime(value, "%Y%m%d").date() for value in all_dates]
    print(f"Archive HTML records: {sum(all_dates.values()):,}")
    print(f"Distinct filename reporting dates: {len(all_dates):,}")
    if dates:
        print(f"Filename date range: {min(dates)} to {max(dates)}")
    print(f"Previously screened companies excluded: {len(screened):,}")
    print(f"Ranked unique companies: {len(ranked):,}")
    print(f"Shortlist rows: {len(shortlist):,}")
    print(f"Ranked list: {args.ranked_output}")
    print(f"Shortlist: {args.shortlist_output}")
    print("Filing dates above come from filenames and were sampled from ZIP metadata; no HTML was extracted.")


if __name__ == "__main__":
    main()
