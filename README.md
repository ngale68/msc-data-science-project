# Multimodal Extraction of Financial Metrics from UK Companies House Annual Accounts

MSc Data Science project, Birkbeck, University of London.

## Research question

Does combining table and narrative evidence improve the extraction of selected financial metrics from UK Companies House annual accounts compared with table-only and narrative-only approaches?

## Target metrics

- Turnover/revenue
- Profit before tax
- Total assets less current liabilities
- Net assets

## Experimental systems

1. Table-only
2. Text-only
3. Multimodal fusion

## Initial extraction pipeline

Run the prototype on an HTML/iXBRL filing from the repository root:

```bash
./.venv/bin/python src/extract_financial_metrics.py path/to/filing.html --output results/baseline/filing.json
```

Omit `--output` to print JSON. Existing output files are protected unless
`--overwrite` is specified; create the output directory first if needed. The
input filing is never modified.

The JSON contains independent `table_only` and `text_only` candidates,
`narrative_context`, and `fusion` candidates. Each candidate retains its raw
label, value, period and source reference. Amounts with known currency and
scale are normalized in the original currency, without exchange-rate
conversion. If a unit or scale is unknown, `normalized_value` is blank and
`numeric_value` retains the unscaled number. A year-only header is recorded
as `period_year`, not an invented date.

Fusion can use an explicitly stated narrative unit convention when the metric
and complete reporting period match. It marks cross-source agreement and
conflict and retains both candidates and their references. Duration records
are compared only when both start and end dates are explicit; instant records
require an explicit end date. These are rule-based signals, not calibrated
confidence scores or final adjudications.

This is a conservative starting point, not an evaluated system or a substitute
for manual annotation. It handles HTML table rows with headers in the same
table and explicit values in narrative paragraphs. It does not yet reconstruct
positioned statements, separate one-row tables, CSS-defined hidden content,
or all possible date, label, layout and unit conventions. It does not select
group over company figures or resolve conditional accounting equivalents.
Candidates, including possible note numbers and duplicate records, need
review before evaluation. The primary streams do not use XBRL concept names,
contexts or units. Develop rules on the development split only.

## Main evaluation

The primary evaluation unit is a complete financial record consisting of:

- metric
- value
- unit
- reporting period

Primary metrics:

- Precision
- Recall
- Micro-F1

Secondary analysis:

- Macro-F1
- Per-metric performance
- Field-level performance
- Error analysis
- Bootstrap uncertainty

## Project structure

- `data/` — datasets and annotations
- `notebooks/` — exploratory analysis
- `src/` — reusable Python code
- `configs/` — experiment configuration
- `results/` — experimental outputs
- `dissertation/` — dissertation materials