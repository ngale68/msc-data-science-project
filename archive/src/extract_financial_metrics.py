"""Extract inspectable table, narrative and fused financial-record candidates."""

import argparse
import copy
import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

from preprocessing.audit_discovery_corpus import METRIC_LABEL_PATTERNS


YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
DATE = re.compile(
    r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|"
    r"September|October|November|December)\s+(?:19|20)\d{2}\b",
    re.IGNORECASE,
)
UNIT = re.compile(
    r"(?<!\w)(£|GBP|€|EUR|\$|USD)\s*"
    r"(?:(?:['’]?\s*000s?)|(?P<scale>thousand|million|billion|m|bn))?(?!\w)",
    re.IGNORECASE,
)
AMOUNT = re.compile(
    r"^\s*(?P<currency>£|GBP|€|EUR|\$|USD)?\s*"
    r"(?P<number>\(?\s*[+\-−]?\s*(?:\d{1,3}(?:,\d{3})+|\d+)"
    r"(?:\.\d+)?\s*\)?)\s*"
    r"(?P<scale>thousand|million|billion|k|m|bn)?\s*$",
    re.IGNORECASE,
)
NARRATIVE_METRICS = {
    "turnover": r"turnover|revenue",
    "profit_before_tax": r"(?:profit|loss)(?:\s*/\s*\(?loss\)?)?"
    r"(?:\s+on ordinary activities)?\s+before tax(?:ation)?",
    "total_assets_less_current_liabilities": r"total assets less current liabilities",
    "net_assets": r"net assets|net liabilities|total equity|capital and reserves|"
    r"shareholders['’]? funds",
}
NARRATIVE_VALUE = re.compile(
    r"^\s*(?:was|were|is|are|amounted to|totalled|totaled|"
    r"increased to|decreased to|fell to|rose to|of|:)\s*"
    r"(?P<value>(?:£|GBP|€|EUR|\$|USD)\s*"
    r"\(?\s*[+\-−]?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*\)?"
    r"(?:\s*(?:thousand|million|billion|k|m|bn))?)(?!\d|,\d|\.\d)",
    re.IGNORECASE,
)
CURRENCIES = {"£": "GBP", "GBP": "GBP", "€": "EUR", "EUR": "EUR",
              "$": "USD", "USD": "USD"}
SCALES = {"": 1, "k": 1000, "thousand": 1000, "m": 1000000,
          "million": 1000000, "bn": 1000000000, "billion": 1000000000}


def text_of(node):
    return " ".join(node.get_text(" ", strip=True).replace("\xa0", " ").split())


def visible_document(html):
    soup = BeautifulSoup(html, "html.parser")
    for node in list(soup.find_all(True)):
        if node.parent is None:
            continue
        style = re.sub(r"\s+", "", str(node.get("style", "")).lower())
        name = node.name.lower()
        if (name in {"script", "style", "head", "noscript", "ix:hidden", "ix:header",
                     "xbrli:context", "xbrli:unit"}
                or node.has_attr("hidden")
                or node.get("aria-hidden") == "true"
                or "display:none" in style or "visibility:hidden" in style):
            node.decompose()
    return soup


def metric_for_label(label):
    label = " ".join(label.split()).strip(" :")
    if label.lower() == "total charity funds":
        return None
    for metric, pattern in METRIC_LABEL_PATTERNS.items():
        if pattern.fullmatch(label):
            return metric
    return None


def unit_in(text):
    matches = []
    for match in UNIT.finditer(text):
        scale = (match.group("scale") or "").lower()
        if re.search(r"000", match.group(0)):
            scale = "thousand"
        matches.append((CURRENCIES[match.group(1).upper()], SCALES[scale], match.group(0)))
    unique = {(currency, scale) for currency, scale, _ in matches}
    return matches[0] if len(unique) == 1 else None


def amount_in(raw, inherited_unit=None, label=""):
    match = AMOUNT.fullmatch(raw)
    if not match:
        return None
    number = match.group("number").replace(",", "").replace(" ", "").replace("−", "-")
    if number.startswith("(") != number.endswith(")"):
        return None
    negative = number.startswith("(") and number.endswith(")")
    number = number.strip("()")
    value = Decimal(number)
    if negative:
        value = -abs(value)
    if re.match(r"^(?:loss\b|net liabilities\b)", label, re.IGNORECASE) and value > 0:
        value = -value
    currency = match.group("currency")
    scale = (match.group("scale") or "").lower()
    unit_conflict = bool(currency and inherited_unit
                         and CURRENCIES[currency.upper()] != inherited_unit[0])
    if currency:
        code = CURRENCIES[currency.upper()]
        if unit_conflict:
            unit = None
        elif inherited_unit and not scale:
            unit = (code, inherited_unit[1], inherited_unit[2])
        else:
            unit = (code, SCALES[scale], currency + scale)
    else:
        unit = inherited_unit
        if scale:
            unit = (unit[0], SCALES[scale], unit[2]) if unit else None
    return {
        "raw_value": raw,
        "numeric_value": str(value),
        "normalized_value": str(value * unit[1]) if unit else "",
        "unit_raw": unit[2] if unit else (currency or ""),
        "unit_normalized": unit[0] if unit else "",
        "scale_known": unit is not None,
        "unit_conflict": unit_conflict,
    }


def period_in(text):
    dates = DATE.findall(text)
    years = YEAR.findall(text)
    if len(dates) == 2 and re.search(r"\bfrom\b.+\bto\b", text, re.IGNORECASE):
        try:
            start, end = [
                datetime.strptime(date.title(), "%d %B %Y").date().isoformat()
                for date in dates
            ]
        except ValueError:
            pass
        else:
            if start <= end:
                return {"period_raw": text, "period_start": start,
                        "period_end": end, "period_year": end[:4]}
    if len(set(dates)) == 1 and set(years) == {dates[0][-4:]}:
        try:
            end = datetime.strptime(dates[0].title(), "%d %B %Y").date().isoformat()
        except ValueError:
            end = ""
        if end:
            return {"period_raw": dates[0], "period_start": "",
                    "period_end": end, "period_year": end[:4]}
    if not dates and len(set(years)) == 1:
        return {"period_raw": years[0], "period_start": "",
                "period_end": "", "period_year": years[0]}
    return {"period_raw": "", "period_start": "", "period_end": "", "period_year": ""}


def period_type(metric):
    return ("duration" if metric in {"turnover", "profit_before_tax"} else "instant")


def grid_for_table(table):
    """Expand spans while retaining the original cell and row indices."""
    grid = []
    pending = {}
    rows = [row for row in table.find_all("tr") if row.find_parent("table") is table]
    for row_index, row in enumerate(rows):
        cells = {}
        for column, (remaining, cell, cell_index) in list(pending.items()):
            cells[column] = (cell, cell_index)
            if remaining == 1:
                del pending[column]
            else:
                pending[column] = (remaining - 1, cell, cell_index)
        column = 0
        for cell_index, cell in enumerate(row.find_all(["td", "th"], recursive=False)):
            while column in cells:
                column += 1
            try:
                colspan = max(1, int(cell.get("colspan", 1)))
                rowspan = max(1, int(cell.get("rowspan", 1)))
            except (TypeError, ValueError):
                raise ValueError(f"Invalid table span at row {row_index}") from None
            for offset in range(colspan):
                cells[column + offset] = (cell, cell_index)
                if rowspan > 1:
                    pending[column + offset] = (rowspan - 1, cell, cell_index)
            column += colspan
        grid.append(cells)
    return grid


def table_candidates(soup, document_id):
    candidates = []
    for table_index, table in enumerate(soup.find_all("table")):
        grid = grid_for_table(table)
        for row_index, row in enumerate(grid):
            seen = set()
            for column, (cell, _) in sorted(row.items()):
                if id(cell) in seen:
                    continue
                seen.add(id(cell))
                label = text_of(cell)
                metric = metric_for_label(label)
                if not metric:
                    continue
                for value_column, (value_cell, cell_index) in sorted(row.items()):
                    if value_column <= column or id(value_cell) in seen:
                        continue
                    seen.add(id(value_cell))
                    raw = text_of(value_cell)
                    if not AMOUNT.fullmatch(raw):
                        continue
                    headers = []
                    for header_row in grid[:row_index]:
                        if value_column in header_row:
                            header = text_of(header_row[value_column][0])
                            if header:
                                headers.append(header)
                    # A numeric note column is not a financial value column.
                    if any(re.fullmatch(r"notes?", h, re.IGNORECASE) for h in headers):
                        continue
                    header_text = " ".join(headers)
                    period = period_in(header_text)
                    unit_text = " ".join(
                        text_of(c) for prior in grid[:row_index]
                        for c, _ in prior.values()
                    )
                    unit = unit_in(header_text) or unit_in(unit_text)
                    amount = amount_in(raw, unit, label)
                    if amount is None:
                        continue
                    reference = f"table[{table_index}]/tr[{row_index}]/cell[{cell_index}]"
                    candidates.append({
                        "document_id": document_id, "metric_normalized": metric,
                        "raw_label": label, **amount, **period,
                        "period_type": period_type(metric),
                        "source_type": "table", "source_reference": reference,
                        "evidence_quote": " | ".join(
                            text_of(item[0]) for _, item in sorted(row.items())
                        ),
                        "header_evidence": header_text,
                    })
    return candidates


def narrative_candidates(soup, document_id):
    candidates, contexts = [], []
    nodes = soup.find_all(["p", "div", "li", "h1", "h2", "h3", "h4"])
    for index, node in enumerate(nodes):
        if node.find_parent("table") or node.find(["p", "div", "li"]):
            continue
        text = text_of(node)
        if not text:
            continue
        reference = f"narrative_element[{index}]"
        for metric, pattern in NARRATIVE_METRICS.items():
            for match in re.finditer(rf"\b(?:{pattern})\b", text, re.IGNORECASE):
                # Limit context to the same sentence, without splitting decimals.
                start = max(text.rfind(". ", 0, match.start()), text.rfind("; ", 0, match.start())) + 1
                end_match = re.search(r"[.;](?:\s|$)", text[match.end():])
                end = match.end() + end_match.start() if end_match else len(text)
                sentence = text[start:end].strip()
                period = period_in(sentence)
                unit = unit_in(sentence)
                context = {
                    "document_id": document_id, "metric_normalized": metric,
                    "raw_label": match.group(), **period,
                    "period_type": period_type(metric),
                    "unit_raw": unit[2] if unit else "",
                    "unit_normalized": unit[0] if unit else "",
                    "unit_scale": unit[1] if unit else None,
                    "unit_convention": bool(re.search(
                        r"\b(?:in|using)\s+(?:£|GBP|€|EUR|\$|USD)"
                        r"(?:\s*['’]000s?|\s+(?:thousands?|millions?|billions?))?"
                        r"(?!\s*[\d.,])",
                        sentence, re.IGNORECASE,
                    )),
                    "source_type": "narrative", "source_reference": reference,
                    "evidence_quote": sentence,
                }
                contexts.append(context)
                value_match = NARRATIVE_VALUE.match(text[match.end():end])
                if value_match:
                    amount = amount_in(value_match.group("value"), label=match.group())
                    if amount is not None:
                        candidates.append({**context, **amount})
    return candidates, contexts


def fuse_candidates(tables, narratives, contexts):
    fused = copy.deepcopy(tables + narratives)
    for candidate in fused:
        candidate["supporting_references"] = [candidate["source_reference"]]
        candidate["fusion_status"] = "single_source"
        candidate["fusion_reasons"] = []

    # Context can resolve a missing unit only when metric and full period agree.
    for candidate in fused:
        if (candidate["source_type"] != "table" or candidate["unit_normalized"]
                or candidate["unit_conflict"] or not candidate["period_end"]):
            continue
        compatible = [
            c for c in contexts if c["metric_normalized"] == candidate["metric_normalized"]
            and c["period_end"] == candidate["period_end"] and c["unit_normalized"]
            and c["unit_convention"] and same_period(candidate, c)
        ]
        units = {(c["unit_normalized"], c["unit_scale"]) for c in compatible}
        if len(units) == 1:
            currency, scale = units.pop()
            candidate["normalized_value"] = str(Decimal(candidate["numeric_value"]) * scale)
            candidate["unit_normalized"] = currency
            candidate["unit_raw"] = compatible[0]["unit_raw"]
            candidate["scale_known"] = True
            candidate["supporting_references"].extend(c["source_reference"] for c in compatible)
            candidate["fusion_reasons"].append("unit supplied by matching narrative context")

    # Compare only records with an explicit full reporting date and unit.
    for index, first in enumerate(fused):
        if not first["period_end"] or not first["unit_normalized"] or not first["scale_known"]:
            continue
        for second in fused[index + 1:]:
            if (first["source_type"] == second["source_type"]
                    or first["metric_normalized"] != second["metric_normalized"]
                    or not same_period(first, second)):
                continue
            if not second["unit_normalized"] or not second["scale_known"]:
                continue
            if (first["unit_normalized"] == second["unit_normalized"]
                    and Decimal(first["normalized_value"]) == Decimal(second["normalized_value"])):
                for record, other in ((first, second), (second, first)):
                    if record["fusion_status"] != "conflict":
                        record["fusion_status"] = "agreement"
                    record["supporting_references"].append(other["source_reference"])
                    record["fusion_reasons"].append("same metric, period end, unit and value")
            else:
                for record, other in ((first, second), (second, first)):
                    record["fusion_status"] = "conflict"
                    record.setdefault("conflicting_references", []).append(other["source_reference"])
                    record["fusion_reasons"].append("conflicting value or unit for metric and period end")
    return fused


def same_period(first, second):
    if not first["period_end"] or first["period_end"] != second["period_end"]:
        return False
    if first["period_type"] == "duration":
        return bool(first["period_start"] and first["period_start"] == second["period_start"])
    return True


def extract(html, document_id):
    soup = visible_document(html)
    tables = table_candidates(soup, document_id)
    narratives, contexts = narrative_candidates(soup, document_id)
    return {
        "document_id": document_id, "table_only": tables,
        "text_only": narratives, "narrative_context": contexts,
        "fusion": fuse_candidates(tables, narratives, contexts),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filing", type=Path, help="HTML/iXBRL filing")
    parser.add_argument("--output", type=Path, help="Output JSON file (default: stdout)")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing output file")
    args = parser.parse_args()
    if args.output and args.output.resolve() == args.filing.resolve():
        parser.error("output must not be the input filing")
    html = args.filing.read_bytes()
    result = extract(html, args.filing.stem)
    output = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        with args.output.open("w" if args.overwrite else "x", encoding="utf-8") as file:
            file.write(output)
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
