"""Build the gold-standard file for the drawn sample.

- Filings already annotated in data/annotations/gold_standard_template.csv:
  rows are copied unchanged except sample_number and split (new draw).
- New filings: candidate rows are pre-filled from the visible statement rows
  found by the discovery audit (results/feasibility/discovery_metric_evidence.csv).
  The first statement row in document order is used (Group statements normally
  come before company-only ones). Visible iXBRL facts (outside ix:header /
  ix:hidden) are used only to confirm the period and scale of a displayed
  figure, and as a fallback when the audit found no row. Many filings leave
  group figures untagged, so tags alone would break the Group-first rule.
  These rows are SCREENING AIDS ONLY.
  annotator = "auto_prefill" and adjudication_notes starts with
  "AUTO PRE-FILL - NOT VERIFIED". Every such row must be checked against the
  rendered filing and re-labelled with your initials before the gold is frozen.

Tags are used only to build the annotation candidates, never by the
prediction systems (Table 1 of the proposal).
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data/discovery/Discovery Corpus"
ANN = ROOT / "data/annotations"
OLD_GOLD = ANN / "gold_standard_template.csv"
SELECTION = ANN / "gold_sample_selection.csv"
AUDIT = ROOT / "results/feasibility/discovery_corpus_audit.csv"
OUT = ANN / "gold_standard_v2.csv"
EVIDENCE = ROOT / "results/feasibility/discovery_metric_evidence.csv"

METRICS = ["turnover", "profit_before_tax", "total_assets_less_current_liabilities", "net_assets"]
CONCEPTS = {  # in order of preference
    "turnover": ["TurnoverRevenue"],
    "profit_before_tax": ["ProfitLossOnOrdinaryActivitiesBeforeTax"],
    "total_assets_less_current_liabilities": ["TotalAssetsLessCurrentLiabilities"],
    "net_assets": ["NetAssetsLiabilities", "Equity"],
}
NET_ASSETS_LABEL = re.compile(
    r"net assets|net liabilities|net \(liabilities\)|total equity|capital and reserves|"
    r"shareholders'? funds|members'? (interests|funds)|total funds", re.I)
PBT_LABEL = re.compile(r"(profit|loss).*before tax", re.I)
HEADING = re.compile(
    r"(consolidated |group |company )?(balance sheet|statement of financial position|"
    r"profit and loss account|income statement|statement of comprehensive income|"
    r"statement of income and retained earnings)", re.I)
PERIOD_PHRASE = re.compile(
    r"((?:for the )?(?:year|period|\d+ months?) ended \d{1,2}(?:st|nd|rd|th)? [A-Za-z]+ \d{4}|"
    r"as at \d{1,2}(?:st|nd|rd|th)? [A-Za-z]+ \d{4})", re.I)
CURRENCY = {"GBP": "£", "EUR": "€", "USD": "$"}
NUMBER = re.compile(r"^\(?-?[\d,]+(\.\d+)?\)?$")


def local(tag: str) -> str:
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def text_of(el) -> str:
    return " ".join("".join(el.itertext()).split())


def dmy(iso: str) -> str:
    y, m, d = iso[:10].split("-")
    return f"{d}/{m}/{y}"


def parse_contexts(root):
    ctx = {}
    for c in root.iter("{*}context"):
        dims = {m.get("dimension").split(":")[-1]: (m.text or "").split(":")[-1]
                for m in c.iter("{*}explicitMember")}
        inst = c.find(".//{*}instant")
        if inst is not None:
            per = ("instant", None, inst.text.strip())
        else:
            per = ("duration", c.find(".//{*}startDate").text.strip(), c.find(".//{*}endDate").text.strip())
        ctx[c.get("id")] = {"dims": dims, "period": per}
    units = {}
    for u in root.iter("{*}unit"):
        m = u.find(".//{*}measure")
        units[u.get("id")] = (m.text or "").split(":")[-1] if m is not None else ""
    return ctx, units


def fact_value(el):
    txt = text_of(el)
    fmt = (el.get("format") or "").lower()
    if "zero" in fmt or txt in {"-", "–", "—", ""}:
        v = 0.0
    else:
        digits = txt.replace(",", "").replace(" ", "")
        if "comma" in fmt and "decimal" in fmt and fmt.find("comma") > fmt.find("dot"):
            digits = txt.replace(".", "").replace(",", ".")
        v = float(re.sub(r"[^\d.]", "", digits) or 0)
    v *= 10 ** int(el.get("scale") or 0)
    if el.get("sign") == "-":
        v = -v
    return txt, v


class Locator:
    """Row labels, references, headings and period phrases for a fact element."""

    def __init__(self, root):
        self.tables = {t: i for i, t in enumerate(root.iter("{*}table"), 1)}
        self.order = []          # (element, text) for text-bearing elements, document order
        self.index = {}
        for el in root.iter():
            if not isinstance(el.tag, str):
                continue
            self.index[el] = len(self.order)
            t = (el.text or "").strip()
            if t:
                self.order.append((el, " ".join(t.split())))

    def table_ref(self, el):
        tr = next((a for a in el.iterancestors() if local(a.tag) == "tr"), None)
        if tr is None:
            return None
        table = next(a for a in tr.iterancestors() if local(a.tag) == "table")
        rows = [r for r in table.iter("{*}tr")]
        cells = [text_of(c) for c in tr if local(c.tag) in ("td", "th")]
        label = next((c for c in cells if c and not NUMBER.match(c.replace(" ", ""))
                      and not re.fullmatch(r"\d{1,2}", c) and c not in {"£", "£'000"}), "")
        return f"HTML table {self.tables[table]}, row {rows.index(tr) + 1}", label, " | ".join(cells)

    def positioned_ref(self, el):
        """Rebuild the visual row from absolutely positioned elements with the same top."""
        box = next((a for a in [el, *el.iterancestors()] if "top:" in (a.get("style") or "")), None)
        if box is None:
            return f"HTML element id={el.get('id')}", "", ""
        top = re.search(r"top:\s*([\d.]+)", box.get("style")).group(1)
        page = box.getparent()
        while page is not None and not any("top:" in (c.get("style") or "") for c in page if c is not box):
            page = page.getparent()
        same_row = []
        if page is not None:
            for c in page.iter():
                st = c.get("style") or "" if isinstance(c.tag, str) else ""
                m = re.search(r"top:\s*([\d.]+)", st)
                if m and abs(float(m.group(1)) - float(top)) < 1.5:
                    lm = re.search(r"left:\s*([\d.]+)", st)
                    t = text_of(c)
                    if t:
                        same_row.append((float(lm.group(1)) if lm else 0.0, t))
        same_row.sort()
        texts = list(dict.fromkeys(t for _, t in same_row))
        label = next((t for t in texts if not NUMBER.match(t.replace(" ", ""))
                      and not re.fullmatch(r"\d{1,2}", t) and t not in {"£", "£'000"}), "")
        return f"HTML element id={el.get('id')}, positioned row top={top}", label, " | ".join(texts)

    def look_back(self, el, pattern, limit=600):
        i = self.index.get(el, 0)
        for j in range(min(i, len(self.order)) - 1, max(-1, i - limit), -1):
            m = pattern.search(self.order[j][1])
            if m:
                return m.group(0)
        return ""


def prefill(filename, audit_row):
    root = etree.parse(str(CORPUS / filename), etree.XMLParser(huge_tree=True, recover=True)).getroot()
    ctx, units = parse_contexts(root)
    loc = Locator(root)
    hidden = set()
    for h in list(root.iter("{*}hidden")) + list(root.iter("{*}header")):
        hidden.update(h.iter())

    facts = defaultdict(list)  # metric -> list of fact dicts
    for el in root.iter("{*}nonFraction"):
        if el in hidden or el.get("{http://www.w3.org/2001/XMLSchema-instance}nil") == "true":
            continue
        concept = el.get("name", "").split(":")[-1]
        for metric, names in CONCEPTS.items():
            if concept not in names:
                continue
            c = ctx.get(el.get("contextRef"))
            if c is None or set(c["dims"]) - {"GroupCompanyDataDimension"}:
                continue
            raw, val = fact_value(el)
            scope = "group" if c["dims"].get("GroupCompanyDataDimension") == "Consolidated" else "company"
            ref = loc.table_ref(el) or loc.positioned_ref(el)
            facts[metric].append(dict(el=el, concept=concept, pref=names.index(concept), raw=raw,
                                      val=val, scope=scope, ctxid=el.get("contextRef"),
                                      period=c["period"], unit=units.get(el.get("unitRef"), ""),
                                      scale=int(el.get("scale") or 0), ref=ref[0], label=ref[1],
                                      row=ref[2], sign=el.get("sign") == "-"))

    company = next((text_of(e) for e in root.iter("{*}nonNumeric")
                    if e.get("name", "").endswith("EntityCurrentLegalOrRegisteredName")), "")
    tagged_by_text = defaultdict(list)
    for el in root.iter("{*}nonFraction"):
        if el in hidden:
            continue
        c = ctx.get(el.get("contextRef"))
        if c is not None:
            tagged_by_text[clean_num(text_of(el))].append((el, c))
    file_scales = [int(el.get("scale") or 0) for el in root.iter("{*}nonFraction")
                   if el.get("unitRef") and el not in hidden]
    usual_scale = max(set(file_scales), key=file_scales.count) if file_scales else 0
    pages = [d for d in root.iter("{*}div") if "portraitpage" in (d.get("class") or "").lower().split()]
    af_pages = [d for d in root.iter("{*}div") if "af-page" in (d.get("class") or "").lower().split()]
    tables = list(root.iter("{*}table"))

    rows = []
    for metric in METRICS:
        visible = visible_rows(filename, metric)
        if visible:
            rows += rows_from_visible(metric, visible, tagged_by_text, usual_scale, units, loc,
                                      tables, pages, af_pages, audit_row)
            continue
        fl = facts.get(metric, [])
        if metric == "net_assets":
            fl = [f for f in fl if f["concept"] != "Equity" or NET_ASSETS_LABEL.search(f["label"] or "")]
        if fl and any(f["scope"] == "group" for f in fl):
            fl = [f for f in fl if f["scope"] == "group"]          # Group-first rule
        by_period = defaultdict(list)
        for f in fl:
            by_period[f["period"]].append(f)
        if not by_period:
            rows.append(absent_row(filename, metric, audit_row))
            continue
        for period, group in sorted(by_period.items(), key=lambda kv: kv[0][2], reverse=True):
            group.sort(key=lambda f: (f["pref"], loc.index.get(f["el"], 0)))
            main = group[0]
            values = {round(f["val"], 2) for f in group}
            notes = []
            status = "present"
            if len(values) > 1:
                status = "conflicting"
                notes.append(f"tagged values differ for this period: {sorted(values)}")
            if metric == "profit_before_tax" and main["label"] and not PBT_LABEL.search(main["label"]):
                status = "ambiguous"
                notes.append(f"PBT tag sits on row labelled '{main['label']}'; apply the PBT-equivalence rule")
            if main["concept"] == "Equity":
                notes.append("value from total Equity tag (no NetAssetsLiabilities tag)")
            if main["unit"] != "GBP":
                notes.append(f"non-GBP unit {main['unit']}; source currency preserved")
            kind, start, end = period
            heading = loc.look_back(main["el"], HEADING)
            phrase = loc.look_back(main["el"], PERIOD_PHRASE)
            if phrase and not phrase_matches(phrase, end):
                phrase = ""
            raw_display = f"({main['raw']})" if main["sign"] and "(" in main["row"] else (
                f"-{main['raw']}" if main["sign"] else main["raw"])
            cur = CURRENCY.get(main["unit"], main["unit"])
            unit_raw = cur if main["scale"] == 0 else f"{cur}'000" if main["scale"] == 3 else f"{cur} (scale {main['scale']})"
            scope_txt = "Group" if main["scope"] == "group" else "Company-only"
            rows.append(dict(
                metric_normalized=metric, annotation_status=status, raw_label=main["label"],
                raw_value=raw_display, normalized_value=fmt_num(main["val"]), unit_raw=unit_raw,
                unit_normalized=main["unit"], period_raw=phrase, period_type=kind,
                period_start=dmy(start) if start else "", period_end=dmy(end), source_type="table"
                if main["ref"].startswith("HTML table") or "positioned" in main["ref"] else "narrative",
                source_section=tidy_section(heading if re.search(r"group|consolidated|company", heading, re.I)
                                            else f"{scope_txt} {heading}" if heading else ""),
                source_reference=f"{main['ref']}, context {main['ctxid']}",
                evidence_quote=main["row"][:300],
                additional_evidence_references="; ".join(
                    dict.fromkeys(f"{f['ref']}, context {f['ctxid']}" for f in group[1:] if f["ref"] != main["ref"])),
                adjudication_notes="AUTO PRE-FILL - NOT VERIFIED. " + " ".join(
                    [f"iXBRL concept {main['concept']} (screening only)."] + notes
                    + ([] if phrase else ["period_raw not found near the figure; fill from the column header."])),
            ))
    for r in rows:
        r["company_name"] = company
    return rows


def clean_num(t: str) -> str:
    return re.sub(r"[£€$\s()]", "", t or "").replace("\u2212", "-")


_EVIDENCE = None


def visible_rows(filename, metric):
    """Audit statement rows for this filing/metric that carry full numeric amounts."""
    global _EVIDENCE
    if _EVIDENCE is None:
        _EVIDENCE = defaultdict(list)
        with EVIDENCE.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r["candidate_type"] == "explicit_statement_row" and r["evidence_status"] == "numeric_amount_detected":
                    _EVIDENCE[(r["filename"], r["metric_id"])].append(r)
    out = []
    for r in _EVIDENCE.get((filename, metric), []):
        cells = [c.strip() for c in r["candidate_value_cells"].split("|") if c.strip()]
        cells = [c for c in cells if re.fullmatch(r"[£€$]?\s*\(?\s*-?[\d,]+(\.\d+)?\s*\)?", c)]
        if not cells:
            continue
        m = re.match(r"(table|portrait_page|accounts_form_page)\[(\d+)\]/(?:tr\[(\d+)\]|y=([\d.]+)pt|row\[(\d+)\])",
                     r["source_reference"])
        kind, idx = m.group(1), int(m.group(2))
        sub = m.group(3) or m.group(4) or m.group(5)
        out.append(dict(kind=kind, idx=idx, sub=sub, label=r["raw_label"], cells=cells[:2],
                        excerpt=r["evidence_excerpt"], ref=r["source_reference"]))
    order = {"accounts_form_page": 0, "portrait_page": 0, "table": 1}
    out.sort(key=lambda v: (order[v["kind"]], v["idx"], float(v["sub"] or 0)))
    return out


def human_ref(v):
    if v["kind"] == "table":
        return f"HTML table {v['idx'] + 1}, row {int(v['sub']) + 1}"
    if v["kind"] == "portrait_page":
        return f"HTML page {v['idx'] + 1}, positioned row y={v['sub']}pt"
    return f"Accounts form page {v['idx'] + 1}, row {int(v['sub']) + 1}"


BS_HEADING = re.compile(r"(consolidated |group |company )?(balance sheet|statement of financial position)", re.I)
PL_HEADING = re.compile(r"(consolidated |group |company )?(profit and loss account|income statement|"
                        r"statement of comprehensive income|statement of income and retained earnings)", re.I)


def section_for(v, loc, tables, pages, af_pages, metric=""):
    pat = PL_HEADING if metric in ("turnover", "profit_before_tax") else BS_HEADING
    try:
        if v["kind"] == "table":
            return loc.look_back(tables[v["idx"]], pat) or ""
        page = (pages if v["kind"] == "portrait_page" else af_pages)[v["idx"]]
        m = pat.search(text_of(page)[:800])
        return m.group(0) if m else ""
    except IndexError:
        return ""


def parse_cell(c):
    neg = "(" in c or "-" in c or "\u2212" in c
    v = float(re.sub(r"[^\d.]", "", c))
    return (-v if neg else v), neg


THOUSANDS = re.compile(r"£\s*['’]?\s*000|£k\b|\(£000\)|€\s*['’]?000", re.I)


def container_text(v, tables, pages, af_pages):
    try:
        if v["kind"] == "table":
            return text_of(tables[v["idx"]])
        return text_of((pages if v["kind"] == "portrait_page" else af_pages)[v["idx"]])
    except IndexError:
        return ""


def rows_from_visible(metric, visible, tagged_by_text, usual_scale, units, loc, tables, pages, af_pages, a):
    main = visible[0]
    box_text = container_text(main, tables, pages, af_pages)
    others = [v for v in visible[1:] if v["cells"] != main["cells"]]
    same = [v for v in visible[1:] if v["cells"] == main["cells"]]
    section = section_for(main, loc, tables, pages, af_pages, metric)
    fy_end = a["filename_period"]
    fy_end = f"{fy_end[:4]}-{fy_end[4:6]}-{fy_end[6:]}"
    rows = []
    used_ends = []
    for col, cell in enumerate(main["cells"]):
        val, neg = parse_cell(cell)
        notes = []
        hits = [(el, c) for el, c in tagged_by_text.get(clean_num(cell), [])
                if el.get("name", "").split(":")[-1] in CONCEPTS[metric]
                and not (set(c["dims"]) - {"GroupCompanyDataDimension"})]
        if hits and any(h[1]["period"][2] == r_end for r_end in used_ends for h in hits[:1]):
            hits = []   # same period already used by the other column: do not trust this match
        if hits:
            el, c = hits[0]
            kind, start, end = c["period"]
            scale = int(el.get("scale") or 0)
            unit = units.get(el.get("unitRef"), "GBP") or "GBP"
            ctx_txt = f", context {el.get('contextRef')}"
            notes.append(f"period and scale confirmed by iXBRL fact {el.get('name')} (screening only).")
        else:
            kind = "duration" if metric in ("turnover", "profit_before_tax") else "instant"
            y = int(fy_end[:4]) - col
            end = f"{y}{fy_end[4:]}"
            if end.endswith("02-29"):
                end = f"{y}-02-28"
            start, scale, unit, ctx_txt = None, usual_scale, "GBP", ""
            if THOUSANDS.search(box_text):
                scale = 3
                notes.append("£'000 header found in the statement; scale 3 applied.")
            notes.append("NO matching iXBRL fact: period assumed from column order "
                         f"({'current' if col == 0 else 'prior'} year) and scale from the filing's usual tag scale; "
                         "check the column header.")
            if kind == "duration":
                notes.append("period_start left blank; fill from the header.")
        lab = main["label"].lower().strip()
        if val > 0 and not neg and (re.match(r"loss (on ordinary activities )?before tax", lab)
                                    or re.fullmatch(r"(total )?net liabilities:?", lab)):
            val = -val
            notes.append(f"label '{main['label']}' with an unbracketed figure; recorded as negative. Check the sign.")
        if end in used_ends:
            continue
        used_ends.append(end)
        value = val * 10 ** scale
        if others:
            notes.insert(0, "CHECK GROUP-FIRST:")
            notes.append(f"{len(others)} other statement row(s) with different values: "
                         + "; ".join(f"{human_ref(o)} {o['label']} {' | '.join(o['cells'])}" for o in others[:3])
                         + ". Check the Group-first rule picked the right statement.")
        if metric == "net_assets" and re.search(r"liabilit", main["label"], re.I) and val > 0 and not neg:
            notes.append("label mentions liabilities; check the sign.")
        phrase = ""
        cur = CURRENCY.get(unit, unit)
        rows.append(dict(
            metric_normalized=metric, annotation_status="present", raw_label=main["label"], raw_value=cell,
            normalized_value=fmt_num(value), unit_raw=cur if scale == 0 else f"{cur}'000" if scale == 3 else f"{cur} (scale {scale})",
            unit_normalized=unit, period_raw=phrase, period_type=kind,
            period_start=dmy(start) if start else "", period_end=dmy(end), source_type="table",
            source_section=tidy_section(section), source_reference=human_ref(main) + ctx_txt,
            evidence_quote=main["excerpt"][:300],
            additional_evidence_references="; ".join(human_ref(v) for v in same),
            adjudication_notes="AUTO PRE-FILL - NOT VERIFIED. " + " ".join(notes)
            + " period_raw: copy the column-header wording.",
        ))
    return rows


def tidy_section(h):
    h = " ".join(h.split())
    if not h:
        return "CHECK: statement heading not found"
    return h[0].upper() + h[1:].lower()


def phrase_matches(phrase, iso_end):
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)? ([A-Za-z]+) (\d{4})", phrase)
    if not m:
        return False
    try:
        from datetime import datetime
        d = datetime.strptime(f"{m.group(1)} {m.group(2)[:3]} {m.group(3)}", "%d %b %Y").date()
    except ValueError:
        return False
    return d.isoformat() == iso_end[:10]


def fmt_num(v):
    return str(int(v)) if float(v).is_integer() else f"{v:.2f}"


def absent_row(filename, metric, a):
    is_pl = metric in ("turnover", "profit_before_tax")
    status, note = "not_found", "no visible tagged value; confirm no labelled figure appears anywhere."
    if is_pl and a.get("charity_turnover_pbt_rule_candidate") == "TRUE":
        status, note = "not_applicable_charity", "audit flags a charity/SoFA filing; confirm the charity rule applies."
    elif is_pl and a.get("turnover_pbt_exemption_candidate") == "TRUE":
        status, note = "not_disclosed_exempt", ("audit flags income-statement omission / small-companies wording; "
                                                "cite both pieces of evidence and confirm no numeric value elsewhere.")
    if metric == "profit_before_tax" and (a.get("operating_profit_tax_adjacent_candidate_row_count") or "0") != "0":
        status, note = "ambiguous", "operating profit sits next to a tax line; check the PBT-equivalence rule."
    if metric == "profit_before_tax" and a.get("llp_members_tax_rule_candidate") == "TRUE":
        status, note = "ambiguous", "LLP members' tax rule may apply; check the tax note."
    return dict(metric_normalized=metric, annotation_status=status, source_type="",
                adjudication_notes=f"AUTO PRE-FILL - NOT VERIFIED. Suggested status: {note}")


def main():
    with OLD_GOLD.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames
        old = defaultdict(list)
        for r in reader:
            old[r["source_filename"]].append(r)
    audit = {r["filename"]: r for r in csv.DictReader(AUDIT.open(encoding="utf-8-sig", newline=""))}
    selection = list(csv.DictReader(SELECTION.open(encoding="utf-8", newline="")))

    out, changed_split = [], 0
    for s in selection:
        fn = s["filename"]
        if s["previously_annotated"] == "yes":
            for r in old[fn]:
                changed_split += r["split"] != s["split"]
                out.append({**r, "sample_number": s["sample_number"], "split": s["split"]})
            continue
        prows = prefill(fn, audit[fn])
        name = next((r.get("company_name") for r in prows if r.get("company_name")), "")
        for r in prows:
            r["company_name"] = name
            base = dict.fromkeys(header, "")
            base.update(sample_number=s["sample_number"], document_id=fn.rsplit(".", 1)[0],
                        company_number=s["company_number"],
                        split=s["split"], source_filename=fn, annotator="auto_prefill",
                        second_pass_checked="no")
            base.update({k: v for k, v in r.items() if k in header})
            out.append(base)

    with OUT.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=header)
        w.writeheader()
        w.writerows(out)
    print(f"wrote {len(out)} rows to {OUT}")
    print(f"previously annotated rows whose split changed in the new draw: {changed_split}")


if __name__ == "__main__":
    main()
