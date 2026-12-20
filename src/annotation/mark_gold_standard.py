from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AUDIT = REPO_ROOT / "results" / "feasibility" / "discovery_audit.csv"
DEFAULT_GOLD_DIR = REPO_ROOT / "data" / "annotations" / "Gold Standard Sample"
DEFAULT_OUTPUT = REPO_ROOT / "results" / "feasibility" / "discovery_audit_gold_marked.csv"
DEFAULT_PROFILE = REPO_ROOT / "results" / "feasibility" / "gold_standard_profile.md"

METRICS = ["turnover", "profit_before_tax", "total_assets_less_current_liabilities", "net_assets"]
PROFILE_FLAGS = [
    "positioned_layout", "has_profit_and_loss", "signal_pl_omitted", "signal_section_408",
    "signal_group_accounts", "has_auditor_report", "signal_small_companies_regime",
    "signal_micro_entity", "signal_dormant", "signal_charity", "signal_llp",
]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pct(n: int, d: int) -> str:
    return f"{n} ({n / d:.0%})" if d else "0"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Mark gold-standard filings in the discovery audit.")
    ap.add_argument("--audit", type=Path, default=DEFAULT_AUDIT)
    ap.add_argument("--gold-dir", type=Path, default=DEFAULT_GOLD_DIR)
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    ap.add_argument("--profile-output", type=Path, default=DEFAULT_PROFILE)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    if not args.audit.exists():
        print(f"Audit file not found: {args.audit}. Run discovery_audit.py first.", file=sys.stderr)
        return 1
    for out in (args.output, args.profile_output):
        if out.exists() and not args.overwrite:
            print(f"{out} exists; use --overwrite to replace it.", file=sys.stderr)
            return 2

    with args.audit.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = list(reader)

    gold_files = sorted(p for p in args.gold_dir.iterdir()
                        if p.is_file() and p.suffix.lower() in {".html", ".htm", ".xhtml"})
    gold_hash = {p.name: sha256_of(p) for p in gold_files}
    gold_number = {name: i for i, name in enumerate(sorted(gold_hash), start=1)}
    by_name = {r["filename"]: r for r in rows}
    by_hash = {r["sha256"]: r["filename"] for r in rows}

    not_in_discovery = [n for n in gold_hash if n not in by_name]
    renamed = {n: by_hash[h] for n, h in gold_hash.items() if n not in by_name and h in by_hash}
    for r in rows:
        name = r["filename"]
        r["in_gold_standard"] = "yes" if name in gold_hash else "no"
        r["gold_checksum_match"] = ("yes" if gold_hash[name] == r["sha256"] else "no") if name in gold_hash else ""
        r["gold_number"] = gold_number.get(name, "")
    mismatched = [r["filename"] for r in rows if r["gold_checksum_match"] == "no"]

    out_fields = fields[:2] + ["in_gold_standard", "gold_number", "gold_checksum_match"] + fields[2:]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=out_fields)
        w.writeheader()
        w.writerows(rows)

    gold = [r for r in rows if r["in_gold_standard"] == "yes"]
    rest = [r for r in rows if r["in_gold_standard"] == "no"]
    gold_companies = Counter(r["company_number"] for r in gold)

    def block(title: str, key) -> list[str]:
        cats = sorted({key(r) for r in rows}, key=str)
        out = ["", f"## {title}", "", "| Value | Gold | Rest of discovery |", "|---|---|---|"]
        for c in cats:
            out.append(f"| {c} | {pct(sum(key(r) == c for r in gold), len(gold))} "
                       f"| {pct(sum(key(r) == c for r in rest), len(rest))} |")
        return out

    lines = [
        "# Gold-standard sample profile", "",
        f"- Generated: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Gold folder: `{args.gold_dir}`",
        f"- Gold files found: {len(gold_hash)}",
        f"- Matched to discovery audit: {len(gold)}",
        f"- Checksum matches: {sum(r['gold_checksum_match'] == 'yes' for r in gold)}",
        f"- Checksum mismatches: {len(mismatched)}" + (f" ({', '.join(mismatched)})" if mismatched else ""),
        f"- Gold files not in discovery corpus: {len(not_in_discovery)}"
        + (f" ({', '.join(not_in_discovery)})" if not_in_discovery else ""),
        f"- Same content under a different name: {len(renamed)}"
        + (f" ({', '.join(f'{a} = {b}' for a, b in renamed.items())})" if renamed else ""),
        f"- Companies with more than one gold filing: {sum(v > 1 for v in gold_companies.values())}",
    ]
    lines += block("Provisional screening status", lambda r: r["screening_status"])
    lines += block("Reporting year", lambda r: r["reporting_year"])
    lines += ["", "## Target metric coverage (labelled row with a number)", "",
              "| Metric | Gold | Rest of discovery |", "|---|---|---|"]
    for m in METRICS:
        g = sum(int(r[f"{m}_row_with_number"] or 0) > 0 for r in gold)
        o = sum(int(r[f"{m}_row_with_number"] or 0) > 0 for r in rest)
        lines.append(f"| {m} | {pct(g, len(gold))} | {pct(o, len(rest))} |")
    lines += ["", "## Filing structure", "", "| Feature | Gold | Rest of discovery |", "|---|---|---|"]
    for f in PROFILE_FLAGS:
        g = sum(r[f] == "True" for r in gold)
        o = sum(r[f] == "True" for r in rest)
        lines.append(f"| {f} | {pct(g, len(gold))} | {pct(o, len(rest))} |")
    flagged = [r for r in gold if r["screening_status"] != "eligible"]
    lines += ["", "## Gold filings needing review or excluded", ""]
    lines += [f"- {r['gold_number']}. {r['filename']} ({r['company_name']}): {r['screening_status']} - "
              f"{r['screening_reasons']}" for r in flagged] or ["- None"]
    args.profile_output.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Gold files: {len(gold_hash)}; matched: {len(gold)}; checksum mismatches: {len(mismatched)}; "
          f"not in discovery: {len(not_in_discovery)}")
    print(f"Wrote {args.output}\nWrote {args.profile_output}")
    return 0 if not (mismatched or not_in_discovery) else 3


if __name__ == "__main__":
    raise SystemExit(main())
