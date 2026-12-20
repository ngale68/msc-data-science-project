import csv
import argparse
import re
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[2]


METRIC_PATTERNS = {
    "turnover": r"\bturnover\b",
    "revenue": r"\brevenue\b",
    "profit_before_tax": r"\bprofit\s+before\s+tax\b",
    "profit_before_taxation": r"\bprofit\s+before\s+taxation\b",
    "total_assets": r"\btotal\s+assets\b",
    "net_assets": r"\bnet\s+assets\b",
}


def load_visible_text(path):
    """Extract visible text from an HTML filing."""
    with open(path, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f.read(), "xml")

    return soup.get_text(" ", strip=True)


def find_reporting_period_evidence(text):
    """Return short snippets containing reporting-period evidence."""
    patterns = [
        r"year\s+ended.{0,100}",
        r"period\s+ended.{0,100}",
        r"as\s+at.{0,100}",
    ]

    snippets = []

    for pattern in patterns:
        matches = re.finditer(pattern, text, flags=re.IGNORECASE)

        for match in matches:
            snippet = re.sub(r"\s+", " ", match.group(0)).strip()

            if snippet not in snippets:
                snippets.append(snippet)

            if len(snippets) >= 3:
                return snippets

    return snippets


def find_metric_counts(text):
    """Count simple terminology variants for screening only."""
    lower = text.lower()

    counts = {}

    for metric, pattern in METRIC_PATTERNS.items():
        counts[metric] = len(re.findall(pattern, lower))

    return counts


def find_financial_snippets(text):
    """
    Return short snippets around target metric terms.

    These snippets are for manual screening only and are not
    used as extraction results.
    """
    lower = text.lower()

    patterns = [
        r"turnover",
        r"revenue",
        r"profit\s+before\s+tax",
        r"profit\s+before\s+taxation",
        r"total\s+assets",
        r"net\s+assets",
        r"balance\s+sheet",
        r"profit\s+and\s+loss",
        r"statement\s+of\s+financial\s+position",
        r"statement\s+of\s+comprehensive\s+income",
    ]

    snippets = []

    for pattern in patterns:
        match = re.search(pattern, lower)

        if match:
            start = max(0, match.start() - 100)
            end = min(len(text), match.end() + 200)

            snippet = re.sub(
                r"\s+",
                " ",
                text[start:end],
            ).strip()

            if snippet not in snippets:
                snippets.append(snippet)

        if len(snippets) >= 5:
            break

    return snippets


def load_existing_results(output_file):
    """Load previously saved screening decisions, if present."""
    if not output_file.exists():
        return {}

    existing = pd.read_csv(output_file)

    return {
        row["filename"]: row.to_dict()
        for _, row in existing.iterrows()
    }


def save_results(results, output_file):
    """Save screening results to CSV."""
    fieldnames = [
        "filename",
        "company_number",
        "reporting_period_identifiable",
        "sufficient_financial_content",
        "eligible",
        "exclusion_reason",
        "notes",
    ]

    rows = [
        results[filename]
        for filename in sorted(results)
    ]

    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, default=1)
    args = parser.parse_args()
    batch_name = f"batch_{args.batch:02d}"
    input_dir = ROOT / "data/discovery" / batch_name
    inventory_file = ROOT / "results/feasibility" / (
        "filing_inventory.csv" if args.batch == 1 else f"{batch_name}_inventory.csv"
    )
    output_file = ROOT / "results/feasibility" / f"{batch_name}_screening.csv"
    output_file.parent.mkdir(parents=True, exist_ok=True)

    inventory = pd.read_csv(inventory_file, dtype={"company_number": str})

    existing_results = load_existing_results(output_file)

    for _, inventory_row in inventory.iterrows():

        filename = inventory_row["filename"]

        # Skip filings that have already been screened.
        if filename in existing_results:
            continue

        path = input_dir / filename

        if not path.exists():
            print(f"\nWARNING: File not found: {path}")
            continue

        text = load_visible_text(path)

        reporting_periods = find_reporting_period_evidence(text)
        metric_counts = find_metric_counts(text)
        financial_snippets = find_financial_snippets(text)

        print("\n" + "=" * 80)
        print(f"FILE: {filename}")
        print(f"COMPANY NUMBER: {inventory_row['company_number']}")
        print(f"VISIBLE TEXT: {inventory_row['visible_text_chars']:,} characters")
        print(f"TABLE COUNT: {inventory_row['table_count']}")

        print("\nREPORTING-PERIOD EVIDENCE")

        if reporting_periods:
            for snippet in reporting_periods:
                print(f"  {snippet}")
        else:
            print("  No obvious reporting-period evidence found.")

        print("\nTARGET METRIC TERMS")

        for metric, count in metric_counts.items():
            if count > 0:
                print(f"  {metric}: {count}")

        print("\nFINANCIAL CONTENT SNIPPETS")

        if financial_snippets:
            for snippet in financial_snippets:
                print(f"  - {snippet}")
        else:
            print("  No obvious financial-content snippets found.")

        print("\n" + "-" * 80)
        print("MANUAL SCREENING")
        print("-" * 80)

        reporting_period = input(
            "Reporting period identifiable? [y/n]: "
        ).strip().lower()

        sufficient_content = input(
            "Sufficient financial content? [y/n]: "
        ).strip().lower()

        eligible = input(
            "Eligible? [y/n]: "
        ).strip().lower()

        exclusion_reason = input(
            "Exclusion reason (blank if eligible): "
        ).strip()

        notes = input(
            "Notes: "
        ).strip()

        existing_results[filename] = {
            "filename": filename,
            "company_number": inventory_row["company_number"],
            "reporting_period_identifiable": reporting_period,
            "sufficient_financial_content": sufficient_content,
            "eligible": eligible,
            "exclusion_reason": exclusion_reason,
            "notes": notes,
        }

        save_results(existing_results, output_file)

        print(f"\nSaved: {output_file}")

    print("\n" + "=" * 80)
    print("Screening complete.")
    print(f"Results saved to: {output_file}")


if __name__ == "__main__":
    main()
