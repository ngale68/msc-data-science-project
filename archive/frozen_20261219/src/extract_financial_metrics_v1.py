"""Version 1 of the table, narrative and fusion extractors.

Developed on the development split only (see observations/log.txt). v0
(``extract_financial_metrics.py``) is kept unchanged for the record.

Changes from v0
---------------
Table stream (visible statement rows only)
  * Positioned layouts: boxes placed with inline ``top``/``left`` styles are
    grouped into visual lines, so a label box and its amount boxes form a row.
    Column headings are the boxes above that overlap each amount horizontally.
  * Statement period: the latest "year/period ended ..." or "as at ..." date in
    the statement heading region (the 4,000 visible characters before the row)
    is the current period end; the comparative period ends one year earlier.
  * Year-only column headings ("2025") are mapped to those dates. Where a row
    has no headings (for example one-row tables), the first amount is taken as
    the current period and the second as the comparative, the standard UK
    presentation order. Rows with more than two unlabelled amounts are skipped.
  * A bare integer of up to three digits directly after the label, followed by
    two amounts, is treated as a note reference and ignored.
  * Units: column heading, earlier rows of the same table, then unit markers
    such as "£" or "£'000" in the statement heading region.
  * One record per metric and period: the first in document order, because
    consolidated statements are normally presented before company-only ones.

Narrative stream (prose only, never statement rows)
  * Prose is any visible text block of at least eight words, including prose
    wrapped in table cells; statement rows are short label/amount lines.
  * The value is the first currency amount after the metric term in the same
    clause, skipping an "increased by £x" amount when a later one exists.
    A bracketed comparative such as "(2024: £21.7m)" or "vs £x" yields the
    comparative record. The period comes from an explicit date in the sentence
    or, failing that, the filing's main reporting period.

Fusion
  * Starts from the table records. Narrative text may supply a missing period
    (filing-wide reporting date) or unit, flagged ``period_from_text`` or
    ``unit_from_text``. Narrative records are added only for metric/period
    pairs with no table record. Agreement and conflict are flagged; the table
    value is kept on conflict.

No stream reads XBRL tags: ix:header/ix:hidden and hidden content are removed
first (``visible_document`` from v0).
"""

from __future__ import annotations

import argparse
import copy
import json
import re
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from extract_financial_metrics import (
    AMOUNT, CURRENCIES, NARRATIVE_METRICS, SCALES, amount_in, metric_for_label,
    period_in, period_type, text_of, unit_in, visible_document, grid_for_table,
)

MONTHS = ("january|february|march|april|may|june|july|august|september|october|"
          "november|december")
DATE_TXT = rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTHS})\s+((?:19|20)\d{{2}})"
PERIOD_PHRASE = re.compile(
    rf"\b(?:year|period|months|weeks|ended|ending|as\s+at)\b[^.\n]{{0,40}}?\b{DATE_TXT}", re.I)
ANY_DATE = re.compile(rf"\b{DATE_TXT}\b", re.I)
MONTH_NUM = {m: i for i, m in enumerate(MONTHS.split("|"), start=1)}
YEAR_ONLY = re.compile(r"\b((?:19|20)\d{2})\b")
NOTE_REF = re.compile(r"^\d{1,3}[a-z]?$", re.I)
TOP = re.compile(r"(?:^|;)\s*top\s*:\s*(-?[\d.]+)", re.I)
LEFT = re.compile(r"(?:^|;)\s*left\s*:\s*(-?[\d.]+)", re.I)
WIDTH = re.compile(r"(?:^|;)\s*width\s*:\s*(-?[\d.]+)", re.I)
MONEY = re.compile(
    r"(?P<cur>£|GBP|€|EUR|\$|USD)\s?(?P<num>\(?-?\d[\d,]*(?:\.\d+)?\)?)"
    r"(?:\s?(?P<sc>bn|billion|million|thousand|m|k)\b)?", re.I)
WINDOW = 4000


# --------------------------------------------------------------------------- dates
def to_date(day: str, month: str, year: str) -> date | None:
    try:
        return date(int(year), MONTH_NUM[month.lower()], int(day))
    except (KeyError, ValueError):
        return None


def one_year_before(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 29 February
        return d.replace(year=d.year - 1, day=28)


RANGE = re.compile(rf"\b{DATE_TXT}\s*(?:to|until|-|–)\s*{DATE_TXT}", re.I)


class Period(tuple):
    """(end, prior_end). prior_end is the day before the current start when a
    'from X to Y' range is stated, otherwise one year before the end."""

    @property
    def end(self) -> date:
        return self[0]

    @property
    def prior(self) -> date:
        return self[1]


def period_dates(text: str) -> list[Period]:
    found = []
    for m in RANGE.finditer(text):
        start, end = to_date(*m.groups()[:3]), to_date(*m.groups()[3:])
        if start and end and start < end:
            found.append(Period((end, start - timedelta(days=1))))
    rest = RANGE.sub(" ", text)
    for m in PERIOD_PHRASE.finditer(rest):
        d = to_date(*m.groups())
        if d:
            found.append(Period((d, one_year_before(d))))
    return found


def _best(found: list[Period], key) -> Period | None:
    if not found:
        return None
    end = key(found)
    ranged = [p for p in found if p.end == end and p.prior != one_year_before(end)]
    return ranged[0] if ranged else Period((end, one_year_before(end)))


def latest_period(text: str) -> Period | None:
    return _best(period_dates(text), lambda f: max(p.end for p in f))


def main_period(text: str) -> Period | None:
    """Filing-wide reporting period: most frequent end date, latest on ties."""
    found = period_dates(text)
    c = Counter(p.end for p in found)
    return _best(found, lambda f: max(d for d, n in c.items() if n == max(c.values())))


def preceding_text(node, limit: int = WINDOW) -> str:
    parts, total = [], 0
    for s in node.find_all_previous(string=True):
        t = s.strip()
        if not t:
            continue
        parts.append(t)
        total += len(t) + 1
        if total >= limit:
            break
    return " ".join(reversed(parts))


def resolve_period(header: str, position: int | None, n_values: int, current: date | None):
    """Return (period_end, period_raw, how) for one amount, or (None, '', reason)."""
    p = period_in(header) if header else {"period_end": "", "period_year": ""}
    if p.get("period_end"):
        return p["period_end"], p["period_raw"], "header_date"
    if current is None:
        return None, "", "no_statement_period"
    end, prior = current.end, current.prior
    if p.get("period_year"):
        y = int(p["period_year"])
        if y == end.year:
            return end.isoformat(), p["period_year"], "header_year"
        if y == prior.year:
            return prior.isoformat(), p["period_year"], "header_year"
        return None, p["period_year"], "header_year_unmatched"
    if position is not None and n_values <= 2:
        return (end if position == 0 else prior).isoformat(), "", "column_order"
    return None, "", "ambiguous_columns"


def with_dates(cand: dict, end: str) -> dict:
    cand["period_end"] = end
    cand["period_year"] = end[:4]
    if cand["period_type"] == "duration":
        e = date.fromisoformat(end)
        cand["period_start"] = (one_year_before(e) + timedelta(days=1)).isoformat()
    return cand


# --------------------------------------------------------------------- table rows
def html_rows(soup):
    """Yield (label, label_node, [(value_text, header_text, node)], prior_rows_text)."""
    for table in soup.find_all("table"):
        grid = grid_for_table(table)
        for r, row in enumerate(grid):
            cells, seen = [], set()
            for col, (cell, _) in sorted(row.items()):
                if id(cell) not in seen:
                    seen.add(id(cell))
                    cells.append((col, cell))
            for i, (col, cell) in enumerate(cells):
                label = text_of(cell)
                if not metric_for_label(label):
                    continue
                values = []
                for vcol, vcell in cells[i + 1:]:
                    raw = text_of(vcell)
                    if not raw or not AMOUNT.fullmatch(raw):
                        continue
                    headers = [text_of(hr[vcol][0]) for hr in grid[:r] if vcol in hr]
                    if any(re.fullmatch(r"notes?", h, re.I) for h in headers):
                        continue
                    values.append((raw, " ".join(h for h in headers if h), vcell))
                prior = " ".join(text_of(c) for hr in grid[:r] for c, _ in hr.values())
                yield label, cell, values, prior
                break


def positioned_rows(soup):
    """Rebuild label/amount lines from absolutely positioned boxes."""
    boxes = []
    for el in soup.find_all(style=TOP):
        st = el.get("style", "")
        l = LEFT.search(st)
        if not l or el.find(style=TOP):
            continue
        txt = text_of(el)
        if not txt:
            continue
        w = WIDTH.search(st)
        left = float(l.group(1))
        boxes.append({"el": el, "parent": id(el.parent), "top": float(TOP.search(st).group(1)),
                      "left": left, "right": left + (float(w.group(1)) if w else 40.0), "text": txt})
    if len(boxes) < 20:
        return
    by_parent = {}
    for b in boxes:
        by_parent.setdefault(b["parent"], []).append(b)
    for page in by_parent.values():
        page.sort(key=lambda b: (b["top"], b["left"]))
        lines, cur = [], []
        for b in page:
            if cur and abs(b["top"] - cur[0]["top"]) > 2.0:
                lines.append(cur)
                cur = []
            cur.append(b)
        if cur:
            lines.append(cur)
        for li, line in enumerate(lines):
            line.sort(key=lambda b: b["left"])
            for i, b in enumerate(line):
                if not metric_for_label(b["text"]):
                    continue
                values = []
                for v in line[i + 1:]:
                    if not AMOUNT.fullmatch(v["text"]):
                        continue
                    head = []
                    for above in reversed(lines[max(0, li - 40):li]):
                        for h in above:
                            if h["left"] < v["right"] and h["right"] > v["left"] and not AMOUNT.fullmatch(h["text"]):
                                if YEAR_ONLY.search(h["text"]) or re.search(r"[£€$]|GBP|EUR|USD", h["text"]):
                                    head.insert(0, h["text"])
                        if any(YEAR_ONLY.search(x) for x in head) and any(re.search(r"[£€$]", x) for x in head):
                            break
                    values.append((v["text"], " ".join(head[-3:]), v["el"]))
                prior = " ".join(h["text"] for ln in lines[max(0, li - 15):li] for h in ln)
                yield b["text"], b["el"], values, prior
                break


def table_candidates_v1(soup, document_id, doc_period=None, allow_doc_period=False):
    out = []
    for source, rows in (("table", html_rows(soup)), ("positioned", positioned_rows(soup))):
        for label, node, values, prior in rows:
            metric = metric_for_label(label)
            if len(values) >= 3 and NOTE_REF.fullmatch(values[0][0].strip()):
                values = values[1:]
            if not values:
                continue
            context = preceding_text(node)
            current = latest_period(context + " " + prior)
            flags = []
            if current is None and allow_doc_period and doc_period:
                current, flags = doc_period, ["period_from_text"]
            header_unit = None
            for pos, (raw, header, vnode) in enumerate(values):
                end, praw, how = resolve_period(header, pos, len(values), current)
                unit = unit_in(header) or unit_in(prior) or unit_in(context[-1500:])
                header_unit = header_unit or unit
                amount = amount_in(raw, unit, label)
                if amount is None:
                    continue
                cand = {
                    "document_id": document_id, "metric_normalized": metric, "raw_label": label,
                    **amount, "period_raw": praw, "period_start": "", "period_end": "",
                    "period_year": "", "period_type": period_type(metric), "source_type": "table",
                    "source_reference": f"{source}:line{getattr(vnode, 'sourceline', 0)}:"
                                        f"{getattr(vnode, 'sourcepos', 0)}",
                    "evidence_quote": f"{label} | " + " | ".join(v[0] for v in values),
                    "header_evidence": header, "period_rule": how, "flags": list(flags),
                    "_order": (getattr(vnode, "sourceline", 0) or 0, getattr(vnode, "sourcepos", 0) or 0),
                }
                if end:
                    with_dates(cand, end)
                out.append(cand)
    out.sort(key=lambda c: c["_order"])
    return out


# ---------------------------------------------------------------------- narrative
def prose_nodes(soup):
    seen = set()
    for node in soup.find_all(["p", "div", "li", "td", "span"]):
        if node.find(["p", "div", "li", "table", "td"]):
            continue
        if node.name == "span" and node.find_parent(["p", "div", "li", "td"]):
            continue
        text = text_of(node)
        if len(text.split()) < 8 or text in seen:
            continue
        seen.add(text)
        yield node, text


def money_value(m) -> tuple[str, str]:
    return m.group(0), (m.group("sc") or "")


def narrative_candidates_v1(soup, document_id, doc_period):
    out = []
    metric_any = re.compile(r"\b(?:" + "|".join(NARRATIVE_METRICS.values()) + r")\b", re.I)
    for node, text in prose_nodes(soup):
        for sentence in re.split(r"(?<=[.;])\s+(?=[A-Z(])", text):
            for metric, pattern in NARRATIVE_METRICS.items():
                for mm in re.finditer(rf"\b(?:{pattern})\b", sentence, re.I):
                    nxt = metric_any.search(sentence, mm.end())
                    stop = min(nxt.start() if nxt else len(sentence), mm.end() + 160)
                    window = sentence[mm.end():stop]
                    amounts = list(MONEY.finditer(window))
                    if not amounts:
                        continue
                    main = [a for a in amounts
                            if not re.search(r"\bby\s*$", window[:a.start()])
                            and not re.search(r"\(\s*(?:19|20)\d{2}\s*:?\s*$|\bvs\.?\s*$|\bcompared\s+(?:with|to)\s*$",
                                              window[:a.start()])]
                    if not main:
                        continue
                    own = period_dates(sentence)
                    if len({p.end for p in own}) == 1:
                        period, how = own[0], "sentence_date"
                    else:
                        dates = {to_date(*d.groups()) for d in ANY_DATE.finditer(sentence)} - {None}
                        if len(dates) == 1:
                            d = dates.pop()
                            period, how = Period((d, one_year_before(d))), "sentence_date"
                        else:
                            period, how = doc_period, "filing_period"
                    if period is None:
                        continue
                    picks = [(main[0], period.end, how)]
                    for a in amounts:
                        before = window[:a.start()]
                        y = re.search(r"\(\s*((?:19|20)\d{2})\s*:?\s*$", before)
                        if (y and int(y.group(1)) == period.prior.year) or re.search(r"\bvs\.?\s*$", before):
                            picks.append((a, period.prior, "comparative"))
                            break
                    for a, end, how in picks:
                        raw = a.group(0)
                        tail = window[a.end():a.end() + 8]
                        lab = mm.group()
                        if re.match(r"\s*\)?\s*loss\b", tail, re.I):
                            lab = "loss " + lab
                        cur, num, sc = a.group("cur"), a.group("num"), (a.group("sc") or "")
                        amount = amount_in(f"{cur}{num}{(' ' + sc) if sc else ''}".replace("( ", "("),
                                           label=lab) or amount_in(f"{cur}{num}", label=lab)
                        if amount is None:
                            continue
                        cand = {
                            "document_id": document_id, "metric_normalized": metric,
                            "raw_label": mm.group(), **amount, "period_raw": how,
                            "period_start": "", "period_end": "", "period_year": "",
                            "period_type": period_type(metric), "source_type": "narrative",
                            "source_reference": f"narrative:line{getattr(node, 'sourceline', 0)}",
                            "evidence_quote": sentence[:300], "period_rule": how, "flags": [],
                            "_order": (getattr(node, "sourceline", 0) or 0, getattr(node, "sourcepos", 0) or 0),
                        }
                        out.append(with_dates(cand, end.isoformat()))
    return out


# ------------------------------------------------------------------------- fusion
def first_per_key(cands):
    seen, out = set(), []
    for c in cands:
        if not (c["period_end"] and c.get("normalized_value")):
            out.append(c)  # incomplete: kept for diagnostics only
            continue
        k = (c["metric_normalized"], c["period_end"])
        if k in seen:
            continue
        seen.add(k)
        out.append(c)
    return out


def fuse_v1(table_full, narratives, contexts_text_unit):
    fused = copy.deepcopy(table_full)
    for c in fused:
        c["fusion_status"] = "single_source"
    # Unit from narrative: a narrative record with the same metric, period and
    # number (any scale) fixes the table scale.
    for c in fused:
        if c.get("normalized_value") or not c["period_end"]:
            continue
        for n in narratives:
            if n["metric_normalized"] == c["metric_normalized"] and n["period_end"] == c["period_end"]:
                tol = Decimal(str(max(1.0, _precision(n) / 2)))
                for scale in (1, 1000, 1_000_000):
                    if abs(Decimal(c["numeric_value"]) * scale - Decimal(n["normalized_value"])) <= tol:
                        c["normalized_value"] = str(Decimal(c["numeric_value"]) * scale)
                        c["unit_normalized"] = n["unit_normalized"]
                        c["scale_known"] = True
                        c["flags"].append("unit_from_text")
                        break
                if c.get("normalized_value"):
                    break
        if not c.get("normalized_value") and contexts_text_unit:
            cur, scale = contexts_text_unit
            c["normalized_value"] = str(Decimal(c["numeric_value"]) * scale)
            c["unit_normalized"] = cur
            c["scale_known"] = True
            c["flags"].append("unit_from_text")
    fused = first_per_key(fused)
    have = {(c["metric_normalized"], c["period_end"]) for c in fused if c["period_end"] and c.get("normalized_value")}
    for n in first_per_key(narratives):
        k = (n["metric_normalized"], n["period_end"])
        match = [c for c in fused if (c["metric_normalized"], c["period_end"]) == k and c.get("normalized_value")]
        if not match:
            if n.get("normalized_value"):
                nn = copy.deepcopy(n)
                nn["fusion_status"] = "narrative_fill"
                fused.append(nn)
                have.add(k)
            continue
        t = match[0]
        tol = Decimal(str(max(1.0, _precision(n) / 2)))
        if abs(Decimal(t["normalized_value"]) - Decimal(n["normalized_value"])) <= tol:
            t["fusion_status"] = "agreement"
            if "agreed" not in t["flags"]:
                t["flags"].append("agreed")
        else:
            t["fusion_status"] = "conflict"
            if "conflict" not in t["flags"]:
                t["flags"].append("conflict")
    return fused


def _precision(c) -> float:
    m = re.search(r"\d[\d,]*(?:\.(\d+))?", c.get("raw_value", ""))
    try:
        scale = abs(Decimal(c["normalized_value"]) / Decimal(c["numeric_value"])) if Decimal(c["numeric_value"]) else 1
    except Exception:
        scale = 1
    dec = len(m.group(1)) if m and m.group(1) else 0
    return float(scale) * 10 ** -dec


def narrative_unit_convention(soup):
    """A filing-wide statement such as 'amounts are presented in £'000'."""
    text = text_of(soup)
    m = re.search(r"\b(?:presented|stated|expressed|shown|rounded)\b[^.]{0,60}?\b(?:in|to the nearest)\s+"
                  r"(£|GBP|€|EUR|\$|USD)\s*(['’]?000s?|thousands?|millions?|m\b)?", text, re.I)
    if not m:
        return None
    sc = (m.group(2) or "").lower()
    scale = 1000 if "000" in sc or sc.startswith("thousand") else 1_000_000 if sc.startswith(("million", "m")) else 1
    return CURRENCIES[m.group(1).upper()], scale


def strip_private(cands):
    for c in cands:
        c.pop("_order", None)
    return cands


def extract(html, document_id):
    soup = visible_document(html)
    doc_text = text_of(soup)
    doc_period = main_period(doc_text)
    table = first_per_key(table_candidates_v1(soup, document_id))
    table_full = table_candidates_v1(soup, document_id, doc_period, allow_doc_period=True)
    narratives = narrative_candidates_v1(soup, document_id, doc_period)
    text_only = first_per_key(sorted(narratives, key=lambda c: c["_order"]))
    fusion = fuse_v1(table_full, narratives, narrative_unit_convention(soup))
    return {
        "document_id": document_id, "version": "v1",
        "filing_period_end": doc_period.end.isoformat() if doc_period else "",
        "table_only": strip_private(table), "text_only": strip_private(text_only),
        "narrative_context": [], "fusion": strip_private(fusion),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("filing", type=Path)
    args = ap.parse_args()
    print(json.dumps(extract(args.filing.read_bytes(), args.filing.stem), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
