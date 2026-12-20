# Corpus Selection Protocol

## Purpose

Define the criteria used to construct the discovery corpus for the extraction experiments. The protocol is intended to provide a consistent and reproducible basis for screening Companies House annual accounts.

## Inclusion criteria

A filing is eligible for the discovery corpus if:

1. It is an electronically filed Companies House accounts document available as usable HTML/iXBRL.
2. The document can be parsed successfully and contains usable visible financial-account information.
3. The reporting period can be identified from evidence within the filing.
4. The filing contains sufficient financial-statement and/or narrative content to support meaningful annotation of the selected target metrics.

## Exclusion criteria

A filing is excluded if:

- the HTML/iXBRL content cannot be parsed or is unusable;
- the reporting period cannot be identified;
- the document contains insufficient financial information to support meaningful annotation of the target metrics;
- it is a duplicate of another filing selected for the corpus.

Dormant-company status is not, by itself, an exclusion criterion. However, dormant or other minimal accounts may be excluded where their limited financial content does not provide sufficient evidence for the extraction task.

## Reporting-period identification

The reporting period should be established from the filing itself rather than inferred solely from the filename.

Relevant evidence may include expressions such as:

- `year ended [date]`
- `period ended [date]`
- `as at [date]`

The filename reporting-period field is retained as metadata but is not treated as the sole evidence of the accounting period.

## Metric feasibility

The four initial target concepts are:

- turnover/revenue
- profit before taxation
- total assets less current liabilities
- net assets

The automated audit records metric-labelled rows with numeric-looking cells in HTML tables, positioned statement layouts, and Companies House accounts-form (`af-page`/`af-cell`) layouts, including recognized label variants such as “Total net assets”. It also records narrative paragraphs where a metric term appears near a number, but these are review candidates rather than confirmed metric values. Income-statement omission detection covers wording such as “has not been delivered” as well as common filed, included, prepared, and presented variants. The audit adds rule-aware review signals for charity/SoFA cases, possible turnover/PBT non-disclosure exemptions, Section 408 group results, conditional LLP PBT evidence, charity-fund reconciliation, and net-current subtotals. These signals do not assign annotation statuses: annotators must still check the filing, confirm no relevant numeric value is disclosed elsewhere before using an exemption, and apply the annotation guide.

Operating-profit rows are not automatically treated as profit before tax. The audit separates rows immediately followed by a tax-on-profit/loss line from rows without that adjacency; even adjacent rows require checking for intervening pre-tax items in the complete statement or relevant notes. An LLP result before members' remuneration and profit shares is only a PBT candidate when the filing also supports the rule that tax on profits is the members' personal liability. Dormancy flags are limited to wording that describes the filing company, rather than any mention of a dormant parent.

The audit is a screening aid, not a final eligibility or annotation decision. Row excerpts and source references should be manually checked, particularly where a number may be a note reference, a comparative value, or a conditional accounting equivalent. A filing is not excluded solely because the automated audit fails to detect a metric.

A target metric will be replaced or removed if it appears in fewer than 25% of eligible development filings or produces fewer than 20 target records in the development set, as specified in the project proposal.

## Automated audit

Run the audit from the repository root:

```bash
./.venv/bin/python src/preprocessing/audit_discovery_corpus.py
```

By default, the script reads `data/discovery/Discovery Corpus` and writes:

- `results/feasibility/discovery_corpus_audit.csv`: one row per filing, with file identity, checksum, reporting-period and statement signals, rule-aware review signals, filing-structure indicators, and per-metric row counts.
- `results/feasibility/discovery_metric_evidence.csv`: candidate metric rows and narrative passages with excerpts and HTML references for manual review.

The script does not alter source filings or determine final inclusion. Use `--input-dir`, `--audit-output`, and `--evidence-output` to change paths; existing output files are protected unless `--overwrite` is supplied.

## Corpus and split

The discovery corpus is expected to contain approximately 250–400 eligible filings.

From this corpus, approximately 80–100 filings will be manually annotated:

- 30–40 development filings
- 50–60 frozen test filings

Where feasible, sampling will be stratified by reporting year and filing structure.

All filings from the same company will remain within the same split. The test set will be selected and frozen before refinement of extraction rules, dictionaries, or fusion weights.

## Screening principle

The screening process prioritises suitability for the research question rather than superficial structural characteristics. In particular, HTML table count, file size and exact keyword counts are not used as standalone eligibility criteria.