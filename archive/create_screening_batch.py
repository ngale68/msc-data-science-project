"""Create a reproducible manual-screening batch from the bulk archive."""

import argparse
import random
import re
import zipfile
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "data/raw/Accounts_Bulk_Data-2026-09-11.zip"
DISCOVERY_DIR = ROOT / "data/discovery"
RESULTS_DIR = ROOT / "results/feasibility"
FILENAME_PATTERN = re.compile(
    r"Prod\d+_\d+_(?P<company>\w+)_(?P<period>\d{8})\.html$"
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, default=2)
    parser.add_argument("--size", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    batch_name = f"batch_{args.batch:02d}"
    output_dir = DISCOVERY_DIR / batch_name
    inventory_file = RESULTS_DIR / f"{batch_name}_inventory.csv"
    if output_dir.exists() and any(output_dir.iterdir()):
        raise SystemExit(f"Refusing to overwrite non-empty directory: {output_dir}")

    screened_companies = set()
    for path in RESULTS_DIR.glob("batch_*_screening.csv"):
        import pandas as pd

        screened_companies.update(
            pd.read_csv(path, dtype={"company_number": str})["company_number"].dropna()
        )

    with zipfile.ZipFile(ARCHIVE) as archive:
        entries = []
        seen_companies = set()
        for name in archive.namelist():
            match = FILENAME_PATTERN.fullmatch(Path(name).name)
            if not match:
                continue
            company = match.group("company")
            if company in screened_companies or company in seen_companies:
                continue
            seen_companies.add(company)
            entries.append((name, company, match.group("period")))

        if len(entries) < args.size:
            raise SystemExit(f"Only {len(entries)} eligible unique companies available")
        chosen = random.Random(args.seed).sample(entries, args.size)
        output_dir.mkdir(parents=True, exist_ok=True)
        inventory_file.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        for name, company, period in chosen:
            filename = Path(name).name
            content = archive.read(name)
            (output_dir / filename).write_bytes(content)
            soup = BeautifulSoup(content, "xml")
            text = soup.get_text(" ", strip=True)
            lower = text.lower()
            period_evidence = re.search(
                r"(?i)(?:year|period)\s+ended.{0,80}?(?:\d{1,2}\s+"
                r"(?:january|february|march|april|may|june|july|august|"
                r"september|october|november|december)\s+\d{4}|"
                r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})|"
                r"(?i:as\s+at).{0,80}?(?:\d{1,2}\s+"
                r"(?:january|february|march|april|may|june|july|august|"
                r"september|october|november|december)\s+\d{4}|"
                r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})",
                text,
            )
            rows.append({
                "filename": filename,
                "company_number": company,
                "filename_period": period,
                "file_size_bytes": len(content),
                "visible_text_chars": len(text),
                "table_count": len(soup.find_all("table")),
                "has_year_reference": bool(re.search(r"\b20\d{2}\b", text)),
                "has_financial_statement_terms": any(term in lower for term in (
                    "statement of financial position", "statement of comprehensive income",
                    "balance sheet", "profit and loss account", "profit and loss",
                )),
                "has_reporting_period_phrase": bool(re.search(
                    r"\b(?:year|period)\s+ended\b|\bas\s+at\b", lower
                )),
                "reporting_period_evidence": period_evidence.group(0).strip()
                if period_evidence else "",
            })

    import csv

    with inventory_file.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Created {len(rows)} filings in {output_dir}")
    print(f"Inventory: {inventory_file}")
    print(f"Sampling seed: {args.seed}")


if __name__ == "__main__":
    main()
