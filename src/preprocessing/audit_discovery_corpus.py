import argparse
import csv
import hashlib
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT_DIR = ROOT / "data/discovery/Discovery Corpus"
DEFAULT_AUDIT_OUTPUT = ROOT / "results/feasibility/discovery_corpus_audit.csv"
DEFAULT_EVIDENCE_OUTPUT = ROOT / "results/feasibility/discovery_metric_evidence.csv"
FILENAME_PATTERN = re.compile(
    r"Prod\d+_\d+_(?P<company>\w+)_(?P<period>\d{8})"
    r"(?:_revised_\d{14})?\.html?$",
    re.IGNORECASE,
)
DATE_PATTERN = re.compile(
    r"\b(?:\d{1,2}\s+"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|"
    r"dec(?:ember)?)\s+\d{4}"
    r"|\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}[/-]\d{1,2}[/-]\d{4}"
    r"|\b20\d{2}\b)",
    re.IGNORECASE,
)
PERIOD_CUE_PATTERN = re.compile(
    r"\b(?:year|period)\s+ended\b|\bas\s+at\b", re.IGNORECASE
)
AMOUNT_PATTERN = re.compile(
    r"^(?P<currency>£|€|\$|¥|GBP|EUR|USD)?\s*"
    r"(?P<number>\(?\s*[−+-]?\s*\d[\d, ]*(?:\.\d+)?\s*\)?)\s*"
    r"(?P<scale>k|m|bn|thousand|million|billion)?$",
    re.IGNORECASE,
)
NARRATIVE_AMOUNT_PATTERN = re.compile(
    r"(?:£|€|\$|¥|GBP|EUR|USD)\s*"
    r"\(?\s*[−+-]?\s*\d[\d,]*(?:\.\d+)?\s*\)?"
    r"(?:\s*(?:k|m|bn|thousand|million|billion))?"
    r"|\(?\s*[−+-]?\s*\d[\d,]*(?:\.\d+)?\s*\)?",
    re.IGNORECASE,
)
METRIC_LABEL_PATTERNS = {
    "turnover": re.compile(r"^(?:turnover|revenue)$", re.IGNORECASE),
    "profit_before_tax": re.compile(
        r"^(?:profit(?:\s*/\s*\(?loss\)?|\s+\(?loss\)?)?|loss)"
        r"(?:\s+on ordinary activities)?\s+before tax(?:ation)?$",
        re.IGNORECASE,
    ),
    "total_assets_less_current_liabilities": re.compile(
        r"^total assets less current liabilities$", re.IGNORECASE
    ),
    "net_assets": re.compile(
        r"^(?:(?:total\s+)?net assets(?:\s*/?\s*\(?liabilities\)?)?|"
        r"net liabilities|net\s*\(liabilities\)\s*/\s*assets|"
        r"total equity|capital and reserves|shareholders'? funds|"
        r"total charity funds)$",
        re.IGNORECASE,
    ),
}
OPERATING_PROFIT_PATTERN = re.compile(
    r"^(?:operating (?:profit|loss)(?:\s*/\s*\(?loss\)?)?"
    r"|operating \(loss\)/profit)$",
    re.IGNORECASE,
)
NARRATIVE_METRIC_PATTERNS = {
    "turnover": re.compile(r"\b(?:turnover|revenue)\b", re.IGNORECASE),
    "profit_before_tax": re.compile(
        r"\b(?:profit(?:\s*/\s*\(?loss\)?|\s+\(?loss\)?)?|loss)"
        r"(?:\s+on ordinary activities)?\s+before tax(?:ation)?\b",
        re.IGNORECASE,
    ),
    "total_assets_less_current_liabilities": re.compile(
        r"\btotal assets less current liabilities\b", re.IGNORECASE
    ),
    "net_assets": re.compile(
        r"\b(?:net assets|net liabilities|total equity|capital and reserves"
        r"|shareholders'? funds)\b",
        re.IGNORECASE,
    ),
}
STATEMENT_PATTERNS = {
    "balance_sheet": re.compile(r"\bbalance sheet\b", re.IGNORECASE),
    "statement_of_financial_position": re.compile(
        r"\bstatement of financial position\b", re.IGNORECASE
    ),
    "profit_and_loss": re.compile(
        r"\bprofit and loss account\b|\bprofit and loss statement\b|\bincome statement\b",
        re.IGNORECASE,
    ),
    "statement_of_comprehensive_income": re.compile(
        r"\bstatement of comprehensive income\b", re.IGNORECASE
    ),
    "statement_of_financial_activities": re.compile(
        r"\bstatement of financial activities\b", re.IGNORECASE
    ),
}
DORMANT_PATTERN = re.compile(
    r"(?<!parent )\b(?:the )?company\s+"
    r"(?:is|was|has been|remains|remained)\s+"
    r"(?:a )?dormant\b"
    r"|(?<!parent )\b(?:the )?company\b.{0,40}\bdormant throughout\b"
    r"|\bdormant throughout\b.{0,40}(?<!parent )\b(?:the )?company\b",
    re.IGNORECASE,
)
TAX_AFTER_OPERATING_PROFIT_PATTERN = re.compile(
    r"^tax(?:ation)?\s+on\s+(?:profit|loss)"
    r"(?:\s*/\s*\(?loss\)?|\s*/\s*\(?profit\)?)?$",
    re.IGNORECASE,
)
INCOME_STATEMENT_DOCUMENT_PATTERN = (
    r"(?:profit\s*(?:and|&)\s*loss(?:\s+account)?|income statement|"
    r"statement of income and retained earnings|"
    r"statement of comprehensive income)"
)
OMISSION_ACTION_PATTERN = (
    r"(?:\b(?:(?:has|have|had)\s+)?not\s+"
    r"(?:(?:being|been|to)\s+)?"
    r"(?:deliver(?:ed)?|fil(?:e|ed)|includ(?:e|ed)|"
    r"prepar(?:e|ed)|present(?:ed)?|submit(?:ted)?)\b"
    r"|\bnot\s+required\s+to\s+(?:be\s+)?"
    r"(?:fil(?:e|ed)|deliver(?:ed)?|includ(?:e|ed)|"
    r"prepar(?:e|ed)|present(?:ed)?|submit(?:ted)?)\b"
    r"|\b(?:does|do|did)\s+not\s+(?:include|contain|comprise)\b"
    r"|\bomitted\b|\bdoes not form part\b)"
)
PNL_OMISSION_PATTERN = re.compile(
    rf"(?:{INCOME_STATEMENT_DOCUMENT_PATTERN}).{{0,160}}"
    rf"{OMISSION_ACTION_PATTERN}"
    rf"|{OMISSION_ACTION_PATTERN}.{{0,160}}"
    rf"(?:{INCOME_STATEMENT_DOCUMENT_PATTERN})",
    re.IGNORECASE,
)
LLP_REVIEW_PATTERN = re.compile(
    r"before members['’]? remuneration and profit shares", re.IGNORECASE
)
LLP_ENTITY_PATTERN = re.compile(
    r"\blimited liability partnership\b|\bLLP\b", re.IGNORECASE
)
LLP_MEMBER_TAX_PATTERN = re.compile(
    r"(?:tax|taxation).{0,120}(?:"
    r"(?:members|partners).{0,100}"
    r"(?:personal liability|liable personally|individually liable|"
    r"responsible for|responsibility)|"
    r"(?:personal liability|liability) of (?:the )?(?:members|partners))|"
    r"(?:members|partners).{0,100}(?:personal liability|individually liable)"
    r".{0,100}(?:tax|taxation)|"
    r"(?:members|partners).{0,100}(?:personally liable|responsible)"
    r".{0,100}(?:tax|taxation)",
    re.IGNORECASE,
)
CHARITY_TAX_REVIEW_PATTERN = re.compile(
    r"exempt from corporation tax|not subject to corporation tax|"
    r"charitable activities.{0,80}exempt from tax",
    re.IGNORECASE,
)
CHARITY_SIGNAL_PATTERN = re.compile(
    r"\b(?:registered charity|charity number|charity registered number|"
    r"charitable company)\b",
    re.IGNORECASE,
)
CHARITY_FUNDS_PATTERN = re.compile(r"^total charity funds$", re.IGNORECASE)
NET_CURRENT_SUBTOTAL_PATTERN = re.compile(
    r"^net current (?:assets|liabilities)$", re.IGNORECASE
)
SMALL_COMPANY_REGIME_PATTERN = re.compile(
    r"(?:micro[- ]entit(?:y|ies) (?:regime|provisions)|"
    r"provisions applicable to companies subject to the small companies regime|"
    r"special provisions relating to companies subject to the small companies regime)",
    re.IGNORECASE,
)
CONTENTS_PATTERN = re.compile(r"\bcontents\b", re.IGNORECASE)
INCOME_STATEMENT_CONTENTS_PATTERN = re.compile(
    r"\b(?:profit and loss|income statement|statement of comprehensive income|"
    r"statement of financial activities)\b",
    re.IGNORECASE,
)
NO_TRADING_OMISSION_PATTERN = re.compile(
    r"(?:no trading|did not trade|dormant throughout|no income or expenditure|"
    r"no income and no expenditure|no transactions during the year|"
    r"no movement(?:s)?(?: in the year)?)"
    r".{0,160}(?:profit and loss|income statement|statement)"
    r"|(?:profit and loss|income statement|statement)"
    r".{0,160}(?:no trading|did not trade|dormant throughout|"
    r"no income or expenditure|no transactions during the year|"
    r"no movement(?:s)?(?: in the year)?)",
    re.IGNORECASE,
)
SECTION_408_PATTERN = re.compile(
    r"section\s+408.{0,180}(?:profit and loss|income statement|"
    r"not included|not delivered|not presented|omitted)"
    r"|(?:profit and loss|income statement).{0,180}section\s+408",
    re.IGNORECASE,
)
GROUP_INCOME_STATEMENT_PATTERN = re.compile(
    r"(?:group|consolidated).{0,100}"
    r"(?:profit and loss|income statement|statement of comprehensive income)"
    r"|(?:profit and loss|income statement|statement of comprehensive income)"
    r".{0,100}(?:group|consolidated)",
    re.IGNORECASE,
)

METRICS = tuple(METRIC_LABEL_PATTERNS)
AUDIT_FIELDS = [
    "filename",
    "filename_parse_valid",
    "company_number",
    "filename_period",
    "reporting_year",
    "file_size_bytes",
    "sha256",
    "visible_text_chars",
    "table_count",
    "positioned_page_count",
    "accounts_form_page_count",
    "reporting_period_identifiable",
    "reporting_period_evidence",
    "statement_types_detected",
    "dormant_wording_detected",
    "profit_and_loss_omission_wording_detected",
    "registered_charity_signal_detected",
    "statement_of_financial_activities_detected",
    "charity_turnover_pbt_rule_candidate",
    "small_company_regime_detected",
    "balance_sheet_only_contents_detected",
    "section_408_omission_detected",
    "group_income_statement_detected",
    "turnover_pbt_exemption_candidate",
    "llp_members_tax_rule_candidate",
    "llp_members_tax_context_missing",
    "income_statement_row_coverage",
    "filing_structure_signal",
    "automated_screening_status",
    "manual_review_reasons",
]
for metric in METRICS:
    AUDIT_FIELDS.extend(
        [
            f"{metric}_numeric_statement_row_count",
            f"{metric}_ambiguous_statement_row_count",
            f"{metric}_candidate_row_references",
            f"{metric}_narrative_value_candidate_count",
        ]
    )
AUDIT_FIELDS.append("operating_profit_candidate_row_count")
AUDIT_FIELDS.extend(
    [
        "operating_profit_tax_adjacent_candidate_row_count",
        "operating_profit_needs_context_row_count",
    ]
)

EVIDENCE_FIELDS = [
    "filename",
    "company_number",
    "filename_period",
    "metric_id",
    "candidate_type",
    "evidence_source",
    "evidence_status",
    "source_reference",
    "raw_label",
    "candidate_value_cells",
    "evidence_excerpt",
]


def normalize_label(value):
    """Normalize whitespace and common footnote suffixes in a row label."""
    label = " ".join(value.replace("\xa0", " ").split()).strip(" :")
    label = re.sub(r"\s*\(?\s*note\s+\d+\s*\)?$", "", label, flags=re.IGNORECASE)
    label = re.sub(r"\s+\d{1,2}$", "", label)
    return label


def has_class_token(classes, token):
    class_names = [classes] if isinstance(classes, str) else classes or []
    return any(str(class_name).lower() == token for class_name in class_names)


def metric_for_label(value):
    label = normalize_label(value)
    if NET_CURRENT_SUBTOTAL_PATTERN.fullmatch(label):
        return "total_assets_less_current_liabilities"
    for metric, pattern in METRIC_LABEL_PATTERNS.items():
        if pattern.fullmatch(label):
            return metric
    if OPERATING_PROFIT_PATTERN.fullmatch(label):
        return "profit_before_tax"
    return None


def metric_label_in_cells(cell_texts, start_index):
    """Match a label spanning adjacent text cells; return metric and last cell."""
    for end_index in range(start_index, min(start_index + 4, len(cell_texts))):
        if end_index > start_index and amount_cell(cell_texts[end_index]):
            break
        label = " ".join(
            " ".join(cell_texts[index].replace("\xa0", " ").split())
            for index in range(start_index, end_index + 1)
        ).strip()
        metric = metric_for_label(label)
        if metric:
            return metric, end_index, label
    return None, start_index, cell_texts[start_index]


def table_row_label(cell_texts):
    """Return a row's leading non-numeric label text."""
    label_parts = []
    for value in cell_texts:
        if amount_cell(value):
            break
        if value.strip():
            label_parts.append(value.strip())
    return normalize_label(" ".join(label_parts))


def candidate_type_for_label(value):
    """Return the review treatment for a recognized statement-row label."""
    label = normalize_label(value)
    if OPERATING_PROFIT_PATTERN.fullmatch(label):
        return "operating_profit_needs_context"
    if CHARITY_FUNDS_PATTERN.fullmatch(label):
        return "charity_funds_needs_reconciliation"
    if NET_CURRENT_SUBTOTAL_PATTERN.fullmatch(label):
        return "net_current_subtotal_context_only"
    return "explicit_statement_row"


def operating_profit_candidate_type(next_row_label):
    if TAX_AFTER_OPERATING_PROFIT_PATTERN.fullmatch(next_row_label):
        return "operating_profit_tax_adjacent_candidate"
    return "operating_profit_needs_context"


def company_dormancy_detected(text):
    return bool(DORMANT_PATTERN.search(text))


def contents_lists_only_balance_sheet(text):
    """Detect a balance-sheet-only contents excerpt as an exemption signal."""
    match = CONTENTS_PATTERN.search(text)
    if not match:
        return False
    contents_excerpt = text[match.start():match.start() + 1200]
    return bool(
        re.search(r"\bbalance sheet\b", contents_excerpt, re.IGNORECASE)
        and not INCOME_STATEMENT_CONTENTS_PATTERN.search(contents_excerpt)
    )


def rule_signals(text):
    """Return rule-aware review signals without assigning annotation labels."""
    is_charity = bool(CHARITY_SIGNAL_PATTERN.search(text))
    has_sofa = bool(STATEMENT_PATTERNS["statement_of_financial_activities"].search(text))
    small_company_regime = bool(SMALL_COMPANY_REGIME_PATTERN.search(text))
    balance_sheet_only_contents = contents_lists_only_balance_sheet(text)
    pnl_omission = bool(PNL_OMISSION_PATTERN.search(text))
    no_trading_omission = bool(NO_TRADING_OMISSION_PATTERN.search(text))
    section_408_omission = bool(SECTION_408_PATTERN.search(text))
    has_group_income_statement = bool(GROUP_INCOME_STATEMENT_PATTERN.search(text))
    llp_rule_wording = bool(LLP_REVIEW_PATTERN.search(text))
    llp_tax_context = bool(LLP_MEMBER_TAX_PATTERN.search(text))
    return {
        "registered_charity": is_charity,
        "sofa": has_sofa,
        "charity_turnover_pbt_review": is_charity and has_sofa,
        "small_company_regime": small_company_regime,
        "balance_sheet_only_contents": balance_sheet_only_contents,
        "section_408_omission": section_408_omission,
        "group_income_statement": has_group_income_statement,
        "turnover_pbt_exemption_candidate": bool(
            (pnl_omission or no_trading_omission
             or (small_company_regime and balance_sheet_only_contents))
            and not section_408_omission
        ),
        "llp_members_tax_rule_candidate": bool(
            LLP_ENTITY_PATTERN.search(text)
            and llp_rule_wording
            and llp_tax_context
        ),
        "llp_members_tax_context_missing": bool(
            LLP_ENTITY_PATTERN.search(text)
            and llp_rule_wording
            and not llp_tax_context
        ),
    }


def amount_cell(value):
    """Return parsed amount metadata for a statement cell, if it looks numeric."""
    text = " ".join(value.replace("\xa0", " ").split())
    if not text or "%" in text:
        return None
    if text in {"-", "−", "–", "—"}:
        return {"kind": "dash", "text": text, "number": None, "currency": False}
    if re.fullmatch(r"[£€$¥]?\s*0{3,}", text):
        return None
    match = AMOUNT_PATTERN.fullmatch(text)
    if not match:
        return None
    number_text = (
        match.group("number")
        .replace("(", "")
        .replace(")", "")
        .replace("−", "-")
        .replace(" ", "")
        .replace(",", "")
    )
    return {
        "kind": "number",
        "text": text,
        "number": Decimal(number_text),
        "currency": bool(match.group("currency")),
    }


def assess_value_cells(values):
    parsed = [amount_cell(value) for value in values]
    parsed = [item for item in parsed if item is not None]
    if not parsed:
        return "label_only", []

    candidate_values = list(parsed)
    if (
        len(candidate_values) >= 3
        and candidate_values[0]["kind"] == "number"
        and not candidate_values[0]["currency"]
        and abs(candidate_values[0]["number"]) <= 10
    ):
        candidate_values = candidate_values[1:]

    numbers = [item for item in candidate_values if item["kind"] == "number"]
    if not numbers:
        return "dash_only", [item["text"] for item in candidate_values]
    if (
        any(item["currency"] or abs(item["number"]) > 10 for item in numbers)
        or len(numbers) >= 2
    ):
        return "numeric_amount_detected", [item["text"] for item in candidate_values]
    return "ambiguous_small_or_note_number", [item["text"] for item in candidate_values]


def table_row_evidence(soup):
    evidence = []
    tables = soup.find_all("table")
    table_indexes = {id(table): index for index, table in enumerate(tables)}
    row_context = {}
    row_indexes = {}
    for table in tables:
        rows = table.find_all("tr")
        for index, row in enumerate(rows):
            row_indexes[id(row)] = index
            next_row_label = ""
            if index + 1 < len(rows):
                next_cells = rows[index + 1].find_all(
                    ["td", "th"], recursive=False
                )
                next_row_label = table_row_label(
                    [cell.get_text(" ", strip=True) for cell in next_cells]
                )
            row_context[id(row)] = next_row_label

    for row in soup.find_all("tr"):
        row_index = row_indexes.get(id(row), 0)
        cells = row.find_all(["td", "th"], recursive=False)
        if not cells:
            continue
        cell_texts = [cell.get_text(" ", strip=True) for cell in cells]
        table = row.find_parent("table")
        table_index = table_indexes.get(id(table), -1) if table else -1
        next_row_label = row_context.get(id(row), "")
        for label_index in range(len(cell_texts)):
            metric, last_label_index, raw_label = metric_label_in_cells(
                cell_texts, label_index
            )
            if not metric:
                continue
            candidate_type = candidate_type_for_label(raw_label)
            if candidate_type == "operating_profit_needs_context":
                candidate_type = operating_profit_candidate_type(next_row_label)
            value_cells = cell_texts[last_label_index + 1:]
            status, candidate_values = assess_value_cells(value_cells)
            reference = f"table[{table_index}]/tr[{row_index}]"
            excerpt = " | ".join(cell_texts)
            evidence.append(
                {
                    "metric_id": metric,
                    "candidate_type": candidate_type,
                    "evidence_source": "html_table_row",
                    "evidence_status": status,
                    "source_reference": reference,
                    "raw_label": raw_label,
                    "candidate_value_cells": " | ".join(candidate_values),
                    "evidence_excerpt": excerpt[:700],
                }
            )
            for consumed_index in range(label_index + 1, last_label_index + 1):
                cell_texts[consumed_index] = ""
    return evidence


def accounts_form_row_evidence(soup):
    """Extract rows from Companies House accounts-form (af-page/af-cell) HTML."""
    evidence = []
    pages = [
        div for div in soup.find_all("div")
        if has_class_token(div.get("class"), "af-page")
    ]
    for page_index, page in enumerate(pages):
        rows = page.find_all(
            "div",
            style=re.compile(r"\bposition\s*:\s*relative\b", re.IGNORECASE),
            recursive=False,
        )
        for row_index, row in enumerate(rows):
            cells = [
                cell for cell in row.find_all("div", recursive=False)
                if has_class_token(cell.get("class"), "af-cell")
            ]
            if not cells:
                continue
            cell_texts = [cell.get_text(" ", strip=True) for cell in cells]
            for label_index in range(len(cell_texts)):
                metric, last_label_index, raw_label = metric_label_in_cells(
                    cell_texts, label_index
                )
                if not metric:
                    continue
                candidate_type = candidate_type_for_label(raw_label)
                if candidate_type == "operating_profit_needs_context":
                    next_row_label = ""
                    if row_index + 1 < len(rows):
                        next_cells = [
                            cell.get_text(" ", strip=True)
                            for cell in rows[row_index + 1].find_all(
                                "div", recursive=False
                            )
                            if has_class_token(cell.get("class"), "af-cell")
                        ]
                        next_row_label = table_row_label(next_cells)
                    candidate_type = operating_profit_candidate_type(next_row_label)
                status, candidate_values = assess_value_cells(
                    cell_texts[last_label_index + 1:]
                )
                evidence.append(
                    {
                        "metric_id": metric,
                        "candidate_type": candidate_type,
                        "evidence_source": "accounts_form_statement_row",
                        "evidence_status": status,
                        "source_reference": (
                            f"accounts_form_page[{page_index}]/row[{row_index}]"
                        ),
                        "raw_label": raw_label,
                        "candidate_value_cells": " | ".join(candidate_values),
                        "evidence_excerpt": " | ".join(cell_texts)[:700],
                    }
                )
                for consumed_index in range(label_index + 1, last_label_index + 1):
                    cell_texts[consumed_index] = ""
    return evidence


def top_position(style):
    match = re.search(r"(?:^|;)\s*top:\s*([\d.]+)pt", style or "", re.IGNORECASE)
    return float(match.group(1)) if match else None


def positioned_row_evidence(soup):
    evidence = []
    pages = [
        div for div in soup.find_all("div")
        if has_class_token(div.get("class"), "portraitpage")
    ]
    for page_index, page in enumerate(pages):
        divs = page.find_all("div")
        value_divs = []
        for div in divs:
            classes = [str(class_name).lower() for class_name in div.get("class", [])]
            if any(class_name.startswith("cr") for class_name in classes):
                y = top_position(div.get("style"))
                text = div.get_text(" ", strip=True)
                if y is not None and text:
                    value_divs.append((y, text))

        for label in divs:
            classes = [str(class_name).lower() for class_name in label.get("class", [])]
            if "clb" not in classes:
                continue
            raw_label = label.get_text(" ", strip=True)
            metric = metric_for_label(raw_label)
            y = top_position(label.get("style"))
            if not metric or y is None:
                continue
            values = [
                text for value_y, text in value_divs if abs(value_y - y) <= 0.2
            ]
            status, candidate_values = assess_value_cells(values)
            candidate_type = candidate_type_for_label(raw_label)
            evidence.append(
                {
                    "metric_id": metric,
                    "candidate_type": candidate_type,
                    "evidence_source": "positioned_statement_row",
                    "evidence_status": status,
                    "source_reference": f"portrait_page[{page_index}]/y={y:.2f}pt",
                    "raw_label": raw_label,
                    "candidate_value_cells": " | ".join(candidate_values),
                    "evidence_excerpt": " | ".join([raw_label, *values])[:700],
                }
            )
    return evidence


def narrative_value_candidates(soup):
    evidence = []
    for element_index, element in enumerate(soup.find_all(["p", "li"])):
        if element.find_parent("table"):
            continue
        text = " ".join(element.get_text(" ", strip=True).split())
        if not text:
            continue
        for metric, pattern in NARRATIVE_METRIC_PATTERNS.items():
            match = pattern.search(text)
            if not match:
                continue
            start = max(0, match.start() - 100)
            end = min(len(text), match.end() + 120)
            excerpt = text[start:end]
            amounts = [
                value.group(0)
                for value in NARRATIVE_AMOUNT_PATTERN.finditer(excerpt)
                if "%" not in excerpt[value.start():min(value.end() + 2, len(excerpt))]
            ]
            if not amounts:
                continue
            evidence.append(
                {
                    "metric_id": metric,
                    "candidate_type": "narrative_value_candidate",
                    "evidence_source": "narrative_paragraph",
                    "evidence_status": "manual_review_required",
                    "source_reference": f"paragraph_or_list[{element_index}]",
                    "raw_label": match.group(0),
                    "candidate_value_cells": " | ".join(amounts),
                    "evidence_excerpt": excerpt[:700],
                }
            )
    return evidence


def first_period_evidence(text):
    for cue in PERIOD_CUE_PATTERN.finditer(text):
        end = min(len(text), cue.end() + 120)
        excerpt = text[max(0, cue.start() - 25):end]
        if DATE_PATTERN.search(excerpt):
            return " ".join(excerpt.split())[:240]
    return ""


def special_review_flags(text):
    flags = []
    signals = rule_signals(text)
    if signals["llp_members_tax_rule_candidate"]:
        flags.append(
            "LLP conditional PBT rule may apply; verify the result and members' tax-liability note"
        )
    elif signals["llp_members_tax_context_missing"]:
        flags.append(
            "LLP members-remuneration wording detected without confirming members' tax-liability context"
        )
    if signals["charity_turnover_pbt_review"]:
        flags.append(
            "Registered charity with SoFA: do not map SoFA income/expenditure/net income to turnover/PBT; retain explicit target metrics"
        )
    elif CHARITY_TAX_REVIEW_PATTERN.search(text):
        flags.append(
            "Charity tax wording detected; verify charity status and whether target metrics are explicitly reported"
        )
    if re.search(r"\btotal charity funds\b", text, re.IGNORECASE):
        flags.append("Total charity funds wording: check reconciliation before net-assets mapping")
    return flags


def audit_filing(path):
    content = path.read_bytes()
    soup = BeautifulSoup(content, "html.parser")
    text = " ".join(soup.stripped_strings)
    filename_match = FILENAME_PATTERN.fullmatch(path.name)
    company_number = filename_match.group("company") if filename_match else ""
    filename_period = filename_match.group("period") if filename_match else ""

    evidence = (
        table_row_evidence(soup)
        + positioned_row_evidence(soup)
        + accounts_form_row_evidence(soup)
        + narrative_value_candidates(soup)
    )
    statement_types = [
        statement for statement, pattern in STATEMENT_PATTERNS.items()
        if pattern.search(text)
    ]
    period_evidence = first_period_evidence(text)
    dormant = company_dormancy_detected(text)
    signals = rule_signals(text)
    pnl_omission = bool(PNL_OMISSION_PATTERN.search(text))
    review_reasons = special_review_flags(text)

    if not filename_match:
        review_reasons.append("Filename does not match the expected Companies House pattern")
    if not period_evidence:
        review_reasons.append("No reporting-period phrase with a nearby date detected")
    if not statement_types:
        review_reasons.append("No primary financial statement terms detected in visible text")
    if dormant:
        review_reasons.append(
            "The filing company is described as dormant; assess its financial content before inclusion"
        )
    if pnl_omission and not signals["section_408_omission"]:
        review_reasons.append(
            "Income-statement omission wording: exemption is only a candidate; verify no numeric target value elsewhere"
        )
    if signals["turnover_pbt_exemption_candidate"]:
        review_reasons.append(
            "Turnover/PBT not-disclosed exemption may apply; verify no numeric disclosure elsewhere; does not exempt balance-sheet metrics"
        )
    if signals["section_408_omission"]:
        review_reasons.append(
            "Section 408 company-only statement omission detected; check consolidated/group results; this wording alone is not a non-disclosure exemption"
        )
    if any(
        row["candidate_type"] == "operating_profit_tax_adjacent_candidate"
        for row in evidence
    ):
        review_reasons.append(
            "Operating-profit rows have an immediately following tax-on-profit/loss line; verify there are no intervening pre-tax items in the complete statement or relevant notes"
        )
    if any(
        row["candidate_type"] == "operating_profit_needs_context"
        for row in evidence
    ):
        review_reasons.append(
            "Operating-profit rows lack an immediately following tax-on-profit/loss line; do not treat as PBT without qualifying statement/note evidence"
        )
    if any(row["candidate_type"] == "net_current_subtotal_context_only" for row in evidence):
        review_reasons.append(
            "Net current assets/liabilities are context only for total assets less current liabilities when non-current assets exist"
        )
    if any(row["candidate_type"] == "charity_funds_needs_reconciliation" for row in evidence):
        review_reasons.append(
            "Total charity funds may support net assets only after reconciliation to the statement-of-financial-position total"
        )

    explicit_rows = [
        row for row in evidence
        if row["candidate_type"] == "explicit_statement_row"
        and row["evidence_status"] == "numeric_amount_detected"
    ]
    if not explicit_rows:
        review_reasons.append("No strong numeric target-metric statement row detected")

    present_metrics = {
        row["metric_id"] for row in explicit_rows
        if row["evidence_source"] in {
            "html_table_row",
            "positioned_statement_row",
            "accounts_form_statement_row",
        }
    }
    has_turnover = "turnover" in present_metrics
    has_pbt = "profit_before_tax" in present_metrics
    has_balance_metric = bool(
        present_metrics & {
            "total_assets_less_current_liabilities",
            "net_assets",
        }
    )
    if has_turnover and has_pbt:
        structure_signal = "turnover_and_pbt_rows_detected"
        income_coverage = "turnover_and_pbt"
    elif has_turnover:
        structure_signal = "partial_income_statement_rows_detected"
        income_coverage = "turnover_only"
    elif has_pbt:
        structure_signal = "partial_income_statement_rows_detected"
        income_coverage = "pbt_only"
    elif has_balance_metric:
        structure_signal = "balance_sheet_metric_rows_only"
        income_coverage = "no_numeric_turnover_or_pbt_row"
    else:
        structure_signal = "no_strong_target_metric_rows_detected"
        income_coverage = "no_numeric_turnover_or_pbt_row"

    if period_evidence and statement_types and explicit_rows:
        screening_status = "candidate_for_manual_review"
    else:
        screening_status = "manual_review_required"

    counts = Counter(
        (row["metric_id"], row["evidence_status"], row["candidate_type"])
        for row in evidence
    )
    narrative_counts = Counter(
        row["metric_id"] for row in evidence
        if row["candidate_type"] == "narrative_value_candidate"
    )
    summary = {
        "filename": path.name,
        "filename_parse_valid": bool(filename_match),
        "company_number": company_number,
        "filename_period": filename_period,
        "reporting_year": filename_period[:4] if filename_period else "",
        "file_size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "visible_text_chars": len(text),
        "table_count": len(soup.find_all("table")),
        "positioned_page_count": sum(
            has_class_token(div.get("class"), "portraitpage")
            for div in soup.find_all("div")
        ),
        "accounts_form_page_count": sum(
            has_class_token(div.get("class"), "af-page")
            for div in soup.find_all("div")
        ),
        "reporting_period_identifiable": bool(period_evidence),
        "reporting_period_evidence": period_evidence,
        "statement_types_detected": ";".join(statement_types),
        "dormant_wording_detected": dormant,
        "profit_and_loss_omission_wording_detected": pnl_omission,
        "registered_charity_signal_detected": signals["registered_charity"],
        "statement_of_financial_activities_detected": signals["sofa"],
        "charity_turnover_pbt_rule_candidate": signals["charity_turnover_pbt_review"],
        "small_company_regime_detected": signals["small_company_regime"],
        "balance_sheet_only_contents_detected": signals["balance_sheet_only_contents"],
        "section_408_omission_detected": signals["section_408_omission"],
        "group_income_statement_detected": signals["group_income_statement"],
        "turnover_pbt_exemption_candidate": signals["turnover_pbt_exemption_candidate"],
        "llp_members_tax_rule_candidate": signals["llp_members_tax_rule_candidate"],
        "llp_members_tax_context_missing": signals["llp_members_tax_context_missing"],
        "income_statement_row_coverage": income_coverage,
        "filing_structure_signal": structure_signal,
        "automated_screening_status": screening_status,
        "manual_review_reasons": "; ".join(review_reasons),
    }
    for metric in METRICS:
        summary[f"{metric}_numeric_statement_row_count"] = counts[
            (metric, "numeric_amount_detected", "explicit_statement_row")
        ]
        summary[f"{metric}_ambiguous_statement_row_count"] = (
            counts[(metric, "ambiguous_small_or_note_number", "explicit_statement_row")]
            + counts[(metric, "dash_only", "explicit_statement_row")]
            + counts[(metric, "label_only", "explicit_statement_row")]
        )
        refs = [
            row["source_reference"] for row in evidence
            if row["metric_id"] == metric
            and row["candidate_type"] != "narrative_value_candidate"
        ]
        summary[f"{metric}_candidate_row_references"] = ";".join(refs[:8])
        summary[f"{metric}_narrative_value_candidate_count"] = narrative_counts[metric]
    summary["operating_profit_candidate_row_count"] = sum(
        row["metric_id"] == "profit_before_tax"
        and row["candidate_type"] in {
            "operating_profit_needs_context",
            "operating_profit_tax_adjacent_candidate",
        }
        for row in evidence
    )
    summary["operating_profit_tax_adjacent_candidate_row_count"] = sum(
        row["candidate_type"] == "operating_profit_tax_adjacent_candidate"
        for row in evidence
    )
    summary["operating_profit_needs_context_row_count"] = sum(
        row["candidate_type"] == "operating_profit_needs_context"
        for row in evidence
    )

    for row in evidence:
        row.update(
            {
                "filename": path.name,
                "company_number": company_number,
                "filename_period": filename_period,
            }
        )

    return summary, evidence


def resolve_path(path):
    return path if path.is_absolute() else ROOT / path


def write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--audit-output", type=Path, default=DEFAULT_AUDIT_OUTPUT)
    parser.add_argument(
        "--evidence-output", type=Path, default=DEFAULT_EVIDENCE_OUTPUT
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing audit outputs.",
    )
    args = parser.parse_args()

    input_dir = resolve_path(args.input_dir)
    audit_output = resolve_path(args.audit_output)
    evidence_output = resolve_path(args.evidence_output)
    if not input_dir.is_dir():
        raise SystemExit(f"Input directory not found: {input_dir}")
    if audit_output == evidence_output:
        raise SystemExit("Audit and evidence outputs must use different paths.")
    if not args.overwrite:
        existing = [path for path in (audit_output, evidence_output) if path.exists()]
        if existing:
            paths = "\n".join(str(path) for path in existing)
            raise SystemExit(
                f"Refusing to overwrite existing output(s):\n{paths}\n"
                "Pass --overwrite to replace them."
            )

    files = sorted(
        path for path in input_dir.iterdir()
        if path.is_file() and path.suffix.lower() in {".html", ".htm"}
    )
    if not files:
        raise SystemExit(f"No HTML filings found in: {input_dir}")

    audit_rows = []
    evidence_rows = []
    for index, path in enumerate(files, start=1):
        summary, evidence = audit_filing(path)
        audit_rows.append(summary)
        evidence_rows.extend(evidence)
        if index % 25 == 0 or index == len(files):
            print(f"Audited {index}/{len(files)} filings.")

    write_csv(audit_output, AUDIT_FIELDS, audit_rows)
    write_csv(evidence_output, EVIDENCE_FIELDS, evidence_rows)

    print("\nAudit summary")
    print(f"  HTML filings: {len(audit_rows)}")
    print(
        "  Unique company numbers: "
        f"{len({row['company_number'] for row in audit_rows if row['company_number']})}"
    )
    print(
        "  Reporting-period evidence: "
        f"{sum(row['reporting_period_identifiable'] for row in audit_rows)}/{len(audit_rows)}"
    )
    print("  Numeric statement rows by metric:")
    for metric in METRICS:
        count = sum(row[f"{metric}_numeric_statement_row_count"] > 0 for row in audit_rows)
        print(f"    {metric}: {count}/{len(audit_rows)} filings")
    print(
        "  Filing-structure signals: "
        f"{dict(sorted(Counter(row['filing_structure_signal'] for row in audit_rows).items()))}"
    )
    print(
        "  Automated screening: "
        f"{dict(sorted(Counter(row['automated_screening_status'] for row in audit_rows).items()))}"
    )
    print(f"  Filing audit: {audit_output}")
    print(f"  Row-level evidence: {evidence_output}")


if __name__ == "__main__":
    main()
