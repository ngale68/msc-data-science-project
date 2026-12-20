"""Audit the discovery corpus and report provisional filing eligibility."""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime
from pathlib import Path

from bs4 import BeautifulSoup

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO_ROOT / "data" / "discovery" / "Discovery Corpus"
DEFAULT_AUDIT = REPO_ROOT / "results" / "feasibility" / "discovery_audit.csv"
DEFAULT_SUMMARY = REPO_ROOT / "results" / "feasibility" / "discovery_audit_summary.md"

FILENAME_RE = re.compile(
    r"^Prod(?P<prod>\d+)_(?P<batch>\d+)_(?P<company>[A-Z0-9]{8})_(?P<period>\d{8})\.x?html?$",
    re.IGNORECASE,
)

MIN_VISIBLE_CHARS = 500  # below this a filing is treated as unusable

MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|november|december"
    "|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
)
DATE_TEXT = rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTHS})\.?,?\s+(\d{{4}})"
PERIOD_RE = re.compile(
    rf"\b(year|period|months|weeks|as\s+at|ended|ending)\b[^.\n]{{0,40}}?\b{DATE_TEXT}",
    re.IGNORECASE,
)
MONTH_NUM = {
    m: i
    for i, names in enumerate(
        [("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
         ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
         ("september", "sep", "sept"), ("october", "oct"), ("november", "nov"),
         ("december", "dec")],
        start=1,
    )
    for m in names
}

# Target metric label patterns (visible text only; XBRL tags are a cross-check).
METRICS = {
    "turnover": re.compile(r"\b(turnover|revenue)\b", re.I),
    "profit_before_tax": re.compile(
        r"\b(profit|loss|\(loss\)|result)\b[^.|]{0,60}?\bbefore\s+(tax|taxation|income\s+tax)\b", re.I
    ),
    "total_assets_less_current_liabilities": re.compile(
        r"\btotal\s+assets\s+less\s+current\s+liabilities\b", re.I
    ),
    "net_assets": re.compile(
        r"\bnet\s+(assets|liabilities)\b|\btotal\s+equity\b|\bshareholders['\u2019]?\s+funds\b"
        r"|\bcapital\s+and\s+reserves\b|\btotal\s+(charity\s+)?funds\b",
        re.I,
    ),
}
# Fragments of iXBRL concept names used only as an independent cross-check.
METRIC_CONCEPTS = {
    "turnover": ("turnoverrevenue", ":revenue"),
    "profit_before_tax": ("profitlossonordinaryactivitiesbeforetax", "profitlossbeforetax"),
    "total_assets_less_current_liabilities": ("totalassetslesscurrentliabilities",),
    "net_assets": ("netassetsliabilities", ":equity"),
}
NUMBER_RE = re.compile(r"\(?-?\d{1,3}(?:,\d{3})+\)?|\(?-?\d{2,}\)?|\b\d\b")

STATEMENTS = {
    "balance_sheet": r"\bbalance\s+sheet\b|\bstatement\s+of\s+financial\s+position\b",
    "profit_and_loss": r"\bprofit\s+and\s+loss\s+account\b|\bincome\s+statement\b"
                       r"|\bstatement\s+of\s+(comprehensive\s+)?income\b",
    "statement_of_financial_activities": r"\bstatement\s+of\s+financial\s+activities\b",
    "cash_flow": r"\b(statement\s+of\s+)?cash\s+flows?\b",
    "changes_in_equity": r"\bstatement\s+of\s+changes\s+in\s+equity\b",
    "directors_report": r"\bdirectors['\u2019]?\s+report\b|\breport\s+of\s+the\s+directors\b",
    "strategic_report": r"\bstrategic\s+report\b",
    "auditor_report": r"\bindependent\s+auditor['\u2019]?s?\s+report\b|\bauditors['\u2019]?\s+report\b",
    "notes": r"\bnotes\s+to\s+the\s+(financial\s+statements|accounts)\b",
}
STATEMENTS = {k: re.compile(v, re.I) for k, v in STATEMENTS.items()}

SIGNALS = {
    "dormant": r"\b(company|entity)\s+(has\s+been|was|is|remained)\s+dormant\b|\bdormant\s+company\b"
               r"|\bhas\s+not\s+traded\b|\bdid\s+not\s+trade\b",
    "pl_omitted": r"(profit\s+and\s+loss\s+account|income\s+statement|statement\s+of\s+comprehensive\s+income)"
                  r"[^.]{0,120}?\bnot\s+(been\s+)?(delivered|filed|included|presented|prepared)\b"
                  r"|\belected\s+not\s+to\s+(deliver|file)\b",
    "section_408": r"\bsection\s+408\b",
    "micro_entity": r"\bmicro[-\s]entit(y|ies)\b",
    "small_companies_regime": r"\bsmall\s+companies['\u2019]?\s+regime\b|\bsection\s+1a\b"
                              r"|\bsmall\s+companies['\u2019]?\s+exemption\b",
    "audit_exemption": r"\bsection\s+477\b|\bsection\s+479a\b|\bexempt\s+from\s+audit\b",
    "charity": r"\bregistered\s+charity\b|\bcharity\s+(no|number|registration)\b|\bcharities\s+act\b",
    "llp": r"\blimited\s+liability\s+partnership\b|\bmembers['\u2019]?\s+remuneration\b",
    "group_accounts": r"\bconsolidated\b|\bgroup\s+(balance\s+sheet|statement|profit)\b",
    "restated": r"\brestated\b|\bprior\s+period\s+adjustment\b",
}
SIGNALS = {k: re.compile(v, re.I) for k, v in SIGNALS.items()}

FIELDS = [
    "sample_number", "filename", "filename_valid", "company_number", "filename_period_end",
    "reporting_year", "company_name", "file_size_bytes", "sha256",
    "parse_ok", "parse_error", "is_ixbrl", "ix_numeric_facts", "ix_text_facts",
    "ixbrl_currencies", "main_currency", "ixbrl_latest_period_end",
    "visible_text_chars", "table_count", "table_rows", "positioned_layout",
    "period_identifiable", "period_end_text", "period_evidence", "period_matches_filename",
    *[f"has_{s}" for s in STATEMENTS],
    *[f"signal_{s}" for s in SIGNALS],
    *[f"{m}_{kind}" for m in METRICS for kind in ("label_hits", "row_with_number", "ixbrl_tagged")],
    "target_metrics_with_label", "duplicate_of", "company_filings_in_corpus",
    "screening_status", "screening_reasons",
]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_text_date(day: str, month: str, year: str) -> date | None:
    try:
        return date(int(year), MONTH_NUM[month.lower().rstrip(".")], int(day))
    except (KeyError, ValueError):
        return None


def by_local(*names: str):
    """Match tags by local name, whatever namespace prefix the filing uses.

    Most filings write ``ix:nonFraction``, but some declare the inline XBRL
    namespace as the default and write ``<nonFraction xmlns=...>``.
    """
    wanted = set(names)

    def match(tag) -> bool:
        local = tag.name.split(":")[-1]
        if local not in wanted:
            return False
        if local == "header" and ":" not in tag.name:
            return "inlinexbrl" in (tag.get("xmlns") or "").lower()  # not an HTML5 <header>
        return True

    return match


def strip_hidden(soup: BeautifulSoup) -> None:
    """Remove content a reader would not see (scripts, iXBRL header, display:none)."""
    for tag in soup.find_all(["script", "style", "head"]) + soup.find_all(by_local("header", "hidden")):
        tag.decompose()
    for tag in soup.find_all(style=re.compile(r"display\s*:\s*none", re.I)):
        tag.decompose()


TOP_RE = re.compile(r"(?:^|;)\s*top\s*:\s*(-?[\d.]+)", re.I)
LEFT_RE = re.compile(r"(?:^|;)\s*left\s*:\s*(-?[\d.]+)", re.I)


def positioned_lines(soup: BeautifulSoup) -> list[str]:
    """Rebuild visual lines from boxes positioned with inline top/left styles.

    Boxes sharing a parent and (rounded) top offset are treated as one line and
    joined left to right, so a label and its amounts become one row of text.
    """
    lines: dict[tuple[int, int], list[tuple[float, str]]] = {}
    for el in soup.find_all(style=TOP_RE):
        style = el.get("style", "")
        t, l = TOP_RE.search(style), LEFT_RE.search(style)
        if not l:
            continue
        txt = " ".join(el.get_text(" ").split())
        if txt:
            key = (id(el.parent), round(float(t.group(1))))
            lines.setdefault(key, []).append((float(l.group(1)), txt))
    if len(lines) < 10:  # not a positioned layout
        return []
    return [" | ".join(x for _, x in sorted(parts)) for parts in lines.values()]


def audit_file(path: Path) -> dict:
    row = {k: "" for k in FIELDS}
    row["filename"] = path.name
    m = FILENAME_RE.match(path.name)
    row["filename_valid"] = bool(m)
    fname_date = None
    if m:
        row["company_number"] = m["company"].upper()
        try:
            fname_date = datetime.strptime(m["period"], "%Y%m%d").date()
            row["filename_period_end"] = fname_date.isoformat()
            row["reporting_year"] = fname_date.year
        except ValueError:
            row["filename_valid"] = False
    row["file_size_bytes"] = path.stat().st_size
    row["sha256"] = sha256_of(path)

    try:
        raw = path.read_bytes().decode("utf-8", errors="replace")
        soup = BeautifulSoup(raw, "html.parser")
    except Exception as exc:  # pragma: no cover - defensive
        row["parse_ok"] = False
        row["parse_error"] = f"{type(exc).__name__}: {exc}"[:200]
        return row
    row["parse_ok"] = True

    # --- iXBRL layer (cross-check only) -------------------------------------
    nonfrac = soup.find_all(by_local("nonfraction"))
    nonnum = soup.find_all(by_local("nonnumeric"))
    row["is_ixbrl"] = bool(nonfrac or nonnum or soup.find(by_local("header")))
    row["ix_numeric_facts"] = len(nonfrac)
    row["ix_text_facts"] = len(nonnum)
    for t in nonnum:
        if (t.get("name") or "").lower().endswith("entitycurrentlegalorregisteredname"):
            row["company_name"] = " ".join(t.get_text(" ").split())[:150]
            break
    # Currency actually used by tagged amounts (unit declarations alone are often
    # software defaults such as EUR/GBP/USD, so they are not counted).
    unit_ccy = {}
    for unit in soup.find_all(by_local("unit")):
        ms = [x.get_text().strip() for x in unit.find_all(by_local("measure"))]
        if len(ms) == 1 and ms[0].lower().startswith("iso4217:"):
            unit_ccy[unit.get("id")] = ms[0].split(":")[-1].upper()
    ccy = Counter(unit_ccy[t.get("unitref")] for t in nonfrac if t.get("unitref") in unit_ccy)
    row["ixbrl_currencies"] = "|".join(c for c, _ in ccy.most_common())
    row["main_currency"] = ccy.most_common(1)[0][0] if ccy else ""
    ends = []
    for t in soup.find_all(by_local("enddate", "instant")):
        try:
            ends.append(date.fromisoformat(t.get_text().strip()[:10]))
        except ValueError:
            pass
    row["ixbrl_latest_period_end"] = max(ends).isoformat() if ends else ""
    names = [(t.get("name") or "").lower() for t in nonfrac]
    for metric, frags in METRIC_CONCEPTS.items():
        row[f"{metric}_ixbrl_tagged"] = sum(any(f in n for f in frags) for n in names)

    if not row["company_name"] and soup.title:
        row["company_name"] = " ".join(soup.title.get_text(" ").split())[:150]

    # --- visible layer ------------------------------------------------------
    strip_hidden(soup)
    text = " ".join(soup.get_text(" ").split())
    row["visible_text_chars"] = len(text)
    tables = soup.find_all("table")
    trs = soup.find_all("tr")
    row["table_count"] = len(tables)
    row["table_rows"] = len(trs)
    positioned = positioned_lines(soup)
    row["positioned_layout"] = bool(
        positioned
        or soup.find(style=re.compile(r"position\s*:\s*absolute", re.I))
        or soup.find(class_=re.compile(r"\baf-(page|cell)\b"))
    )

    # Reporting period from visible text.
    found = Counter()
    evidence = {}
    for pm in PERIOD_RE.finditer(text):
        d = parse_text_date(pm.group(2), pm.group(3), pm.group(4))
        if d:
            found[d] += 1
            evidence.setdefault(d, pm.group(0)[:100])
    if found:
        # Prefer the latest date that is not clearly in the future of the filename date.
        candidates = sorted(found, key=lambda d: (found[d], d), reverse=True)
        best = fname_date if fname_date in found else max(
            (d for d in candidates if found[d] >= 2), default=candidates[0]
        )
        row["period_identifiable"] = True
        row["period_end_text"] = best.isoformat()
        row["period_evidence"] = evidence[best]
        row["period_matches_filename"] = (best == fname_date) if fname_date else ""
    else:
        row["period_identifiable"] = False
        row["period_matches_filename"] = ""

    for name, rx in STATEMENTS.items():
        row[f"has_{name}"] = bool(rx.search(text))
    for name, rx in SIGNALS.items():
        row[f"signal_{name}"] = bool(rx.search(text))

    # Positioned layouts often lack <tr>; use block-level elements as rows too.
    row_texts = [" ".join(tr.get_text(" ").split()) for tr in trs] + positioned
    if not trs or row["positioned_layout"]:
        row_texts += [
            " ".join(el.get_text(" ").split())
            for el in soup.find_all(["div", "p"])
            if not el.find(["div", "p", "table"])
        ]
    metrics_found = []
    for metric, rx in METRICS.items():
        row[f"{metric}_label_hits"] = len(rx.findall(text))
        with_num = sum(1 for rt in row_texts if len(rt) < 400 and rx.search(rt) and NUMBER_RE.search(rx.sub("", rt)))
        row[f"{metric}_row_with_number"] = with_num
        if with_num:
            metrics_found.append(metric)
    row["target_metrics_with_label"] = ";".join(metrics_found)
    return row


def screen(rows: list[dict]) -> None:
    """Add duplicate, company-count and provisional screening columns in place."""
    first_by_hash = {}
    company_counts = Counter(r["company_number"] for r in rows if r["company_number"])
    for r in rows:
        r["duplicate_of"] = first_by_hash.get(r["sha256"], "")
        first_by_hash.setdefault(r["sha256"], r["filename"])
        r["company_filings_in_corpus"] = company_counts.get(r["company_number"], "")

        exclude, review = [], []
        if not r["parse_ok"]:
            exclude.append("unparseable")
        else:
            if int(r["visible_text_chars"] or 0) < MIN_VISIBLE_CHARS:
                exclude.append("insufficient_visible_content")
            if not r["period_identifiable"]:
                exclude.append("reporting_period_not_identified")
            if r["duplicate_of"]:
                exclude.append(f"duplicate_of:{r['duplicate_of']}")
            if not r["target_metrics_with_label"]:
                review.append("no_target_metric_row_found")
            if not r["has_balance_sheet"]:
                review.append("no_balance_sheet_heading")
            if r["period_matches_filename"] is False:
                review.append("period_differs_from_filename")
            if r["signal_dormant"]:
                review.append("dormant_wording")
            if r["signal_charity"]:
                review.append("charity_rules_apply")
            if r["signal_llp"]:
                review.append("llp_rules_apply")
            if not r["is_ixbrl"]:
                review.append("not_ixbrl")
            if r["main_currency"] and r["main_currency"] != "GBP":
                review.append(f"non_gbp_currency:{r['main_currency']}")
            elif "|" in r["ixbrl_currencies"]:
                review.append(f"mixed_currencies:{r['ixbrl_currencies']}")
        if not r["filename_valid"]:
            review.append("filename_pattern_unrecognised")
        if isinstance(r["company_filings_in_corpus"], int) and r["company_filings_in_corpus"] > 1:
            review.append("company_has_multiple_filings")

        r["screening_status"] = "exclude" if exclude else ("review" if review else "eligible")
        r["screening_reasons"] = ";".join(exclude + review)


def write_summary(rows: list[dict], path: Path, input_dir: Path) -> None:
    n = len(rows)
    status = Counter(r["screening_status"] for r in rows)
    reasons = Counter(x.split(":")[0] for r in rows for x in r["screening_reasons"].split(";") if x)
    years = Counter(r["reporting_year"] for r in rows)
    usable = [r for r in rows if r["screening_status"] != "exclude"]
    lines = [
        "# Discovery corpus audit summary", "",
        f"- Generated: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Input folder: `{input_dir}`",
        f"- Filings audited: {n}",
        f"- Distinct companies: {len({r['company_number'] for r in rows})}",
        "", "## Provisional screening status", "", "| Status | Filings |", "|---|---|",
        *[f"| {k} | {status.get(k, 0)} |" for k in ("eligible", "review", "exclude")],
        "", "## Reasons flagged", "", "| Reason | Filings |", "|---|---|",
        *[f"| {k} | {v} |" for k, v in reasons.most_common()],
        "", "## Reporting year (filename)", "", "| Year | Filings |", "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(years.items(), key=lambda kv: str(kv[0]))],
        "", f"## Target metric coverage (non-excluded filings, n = {len(usable)})", "",
        "| Metric | Filings with labelled row + number | Filings with iXBRL tag |", "|---|---|---|",
    ]
    for m in METRICS:
        a = sum(1 for r in usable if r[f"{m}_row_with_number"])
        b = sum(1 for r in usable if r.get(f"{m}_ixbrl_tagged"))
        lines.append(f"| {m} | {a} ({a / max(len(usable), 1):.0%}) | {b} ({b / max(len(usable), 1):.0%}) |")
    lines += ["", "## Filing structure (non-excluded filings)", "", "| Feature | Filings |", "|---|---|"]
    for col in [f"has_{s}" for s in STATEMENTS] + [f"signal_{s}" for s in SIGNALS] + ["positioned_layout"]:
        lines.append(f"| {col} | {sum(1 for r in usable if r[col] is True)} |")
    lines += ["", "Statuses are screening aids only; confirm each decision against the filing "
              "and `corpus_selection.md`."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    description = (__doc__ or "Audit the discovery corpus").splitlines()[0]
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--audit-output", type=Path, default=DEFAULT_AUDIT)
    ap.add_argument("--summary-output", type=Path, default=DEFAULT_SUMMARY)
    ap.add_argument("--workers", type=int, default=None, help="parallel processes (default: CPU count)")
    ap.add_argument("--overwrite", action="store_true", help="replace existing output files")
    args = ap.parse_args(argv)

    files = sorted(p for p in args.input_dir.iterdir()
                   if p.is_file() and p.suffix.lower() in {".html", ".htm", ".xhtml"})
    if not files:
        print(f"No HTML filings found in {args.input_dir}", file=sys.stderr)
        return 1
    for out in (args.audit_output, args.summary_output):
        if out.exists() and not args.overwrite:
            print(f"{out} exists; use --overwrite to replace it.", file=sys.stderr)
            return 2
        out.parent.mkdir(parents=True, exist_ok=True)

    print(f"Auditing {len(files)} filings from {args.input_dir} ...")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(audit_file, files, chunksize=4))
    for i, r in enumerate(rows, start=1):
        r["sample_number"] = i
    screen(rows)

    with args.audit_output.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    write_summary(rows, args.summary_output, args.input_dir)

    status = Counter(r["screening_status"] for r in rows)
    print(f"Wrote {args.audit_output}\nWrote {args.summary_output}")
    print("Status: " + ", ".join(f"{k}={status.get(k, 0)}" for k in ("eligible", "review", "exclude")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
