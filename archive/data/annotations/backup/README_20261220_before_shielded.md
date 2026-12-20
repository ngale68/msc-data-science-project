# Gold-standard annotation template

Use [gold_standard_template.csv](./gold_standard_template.csv) to record the manually verified labels for the development and test filings. Each row represents one target metric for one reporting period, or a `not_found` result when that metric does not appear in the filing.

## How to create rows

- Use the metric IDs from `configs/project.yml`: `turnover`, `profit_before_tax`, `total_assets_less_current_liabilities`, and `net_assets`.
- For `profit_before_tax`, accept explicitly labelled equivalents such as “profit/(loss) on ordinary activities before tax”. Operating profit/(loss) may also be treated as the PBT-equivalent when it is immediately followed by tax on profit/(loss), with no intervening pre-tax items in the complete statement or relevant notes. For an LLP, a result “before members’ remuneration and profit shares” may be treated as the PBT-equivalent only when the filing explicitly states that the LLP has no tax expense because tax on profits is the members’ personal liability. Preserve the displayed label and explain this inference, citing both the statement and tax note, in `adjudication_notes`; do not infer it from the “before members’ remuneration” wording alone.
- For a filing identified as a registered charity and presenting donations and/or charitable activities in its Statement of Financial Activities (SoFA), use `not_applicable_charity` for `turnover` and `profit_before_tax` when the only candidate evidence is SoFA income, expenditure, or net income. Do not map those SoFA categories or totals to turnover or PBT. In `adjudication_notes`, describe the relevant SoFA categories and any other trading activity; make clear that this is a project-specific annotation rule, not a claim that charities cannot earn trading revenue or have taxable profits. Retain `present` when the filing explicitly reports the target metric.
- Net current assets/liabilities are subtotals and are not direct equivalents of `total_assets_less_current_liabilities` when non-current assets exist. Do not substitute or derive the target from those subtotals; retain `not_found` and record them only as context. A narrow derivation is acceptable when the balance sheet shows only current assets and no liabilities, so the complete total is unambiguous; cite the components and explain the calculation in `adjudication_notes`.
- For `net_assets`, accept total equity, capital and reserves, or shareholders' funds as equivalent labels. In charity accounts, total charity funds may represent net assets when they reconcile to the balancing total on the statement of financial position; explain any component sum in `adjudication_notes`. A net-liabilities figure represents negative net assets. Use the total, not individual equity components; if the total must be derived from components, explain and verify the calculation in `adjudication_notes`.
- For a present metric, create one row for each distinct metric and reporting period. Keep comparative periods as separate rows.
- For each metric and period, prefer the Group/consolidated statement value. Use the company-only value only when the corresponding Group value is unavailable, and record which scope supplied the annotation.
- Consolidate repeated evidence for the same value and period into one row. Put other locations supporting that record in `additional_evidence_references`.
- If no record for a target metric can be identified anywhere in a filing, add one row for that document and metric with `annotation_status=not_found`; leave value, unit, period, and evidence fields blank.
- Use `annotation_status=not_disclosed_exempt` for turnover or profit before tax when the filing explicitly says the relevant income statement/profit and loss statement was not filed, delivered, or presented, and no numeric value for the metric is disclosed elsewhere. For micro-entity/small-company filings, this status may also be used when the contents list only a balance sheet and the filing declaration says the accounts were prepared/delivered under the micro-entity or small-companies provisions; cite both pieces of evidence and confirm no numeric value is disclosed elsewhere. This status also covers an explicit no-trading/no-movement disclosure explaining why the statement was not included; explain that reason in `adjudication_notes`.
- Do not mark a metric `not_disclosed_exempt` merely because the company's own statement of comprehensive income is omitted under section 408 when consolidated group results are present. Apply the Group-first rule and check the consolidated statement. A missing income statement does not make balance-sheet metrics exempt.
- Use `ambiguous` or `conflicting` temporarily when the evidence cannot yet support a final label. Resolve these before freezing the gold labels; do not treat them as final evaluation records.

## Field guidance

| Field | What to enter |
|---|---|
| `sample_number` | The number of the sample. |
| `document_id` | Stable project identifier for the filing. |
| `company_number` | Companies House company number; use it to check that a company does not cross the development/test split. |
| `split` | `development` or `test`. |
| `source_filename` | Original filing filename. |
| `metric_normalized` | One of the four metric IDs listed above. |
| `annotation_status` | `present`, `not_found`, `not_disclosed_exempt`, or `not_applicable_charity`. Use `ambiguous` or `conflicting` only as temporary review statuses. |
| `raw_label`, `raw_value` | Label and value as displayed in the filing, preserving signs, punctuation, and scale. |
| `normalized_value` | Numeric value after applying the documented sign and scale rules. Recommended convention: normalize monetary amounts to GBP. If no FX-conversion method is agreed for a non-GBP filing, preserve the source-currency amount and record its ISO currency code as the normalized unit rather than applying an ad hoc rate. |
| `unit_raw`, `unit_normalized` | Unit as displayed and its normalized form (normally `GBP`; if source currency is preserved, use its ISO code such as `EUR` or `USD`). |
| `period_raw` | Period wording as displayed, such as “year ended 31 March 2025” or “as at 31 March 2025”. |
| `period_type` | `duration` for a period of time, or `instant` for a balance-sheet date. |
| `period_start`, `period_end` | Normalized dates in `DD/MM/YYYY` format (for example `31/12/2025`); the scorer converts them to ISO dates (`YYYY-MM-DD`). Leave `period_start` blank for an instant; use `period_end` for the date or end date. |
| `source_type` | `table` or `narrative` for the evidence supporting the annotated value. |
| `source_section` | Statement, note, or narrative section containing the evidence. |
| `source_reference` | Reproducible location, such as table/row/column, note number, heading, or HTML element ID. |
| `evidence_quote` | Short verbatim excerpt sufficient to verify the label, value, unit, and period. |
| `additional_evidence_references` | Other relevant or duplicate locations; separate multiple references with `;`. |
| `annotator` | Annotator initials or project ID. |
| `second_pass_checked` | `yes` or `no`. The plan was an independent check of approximately 20% of annotated filings; the recorded second pass was a targeted review by the same annotator (see the disagreement log). |
| `second_pass_change` | Change made at the second pass, or `none`. |
| `adjudication_notes` | Explain decisions, conflicts, unit conversions, or corrections. |

Keep the raw fields unchanged and apply the same normalization rules to development and test annotations. Pilot and revise the guide using development filings; freeze the test labels after the planned quality checks. Record disagreements and their resolution here. The primary evaluation record is correct only when the normalized metric, value, unit, and reporting period all match.

## Disagreement and correction log

| Date | Filing (split) | Rows | Issue | Resolution |
|---|---|---|---|---|
| 20/12/2026 | All filings with explained absences (35 test, 20 development) | 110 | Rows recorded as `not_found` although the filing explains the absence. | Reclassified to `not_disclosed_exempt` (98) or `not_applicable_charity` (12), with the supporting disclosure cited. Scoring is unaffected because any prediction for a non-present metric is a false positive under either status. |
| 20/12/2026 | P.M.D. Group Limited, Prod223_4319_00589981_20251231 (development) | 4 | Balance-sheet values taken from the company-only statement although a consolidated balance sheet is presented (group-first rule). | Corrected to the consolidated balance sheet: total assets less current liabilities 4,490,389 / 4,422,732; net assets 3,995,284 / 3,871,863. Source section of the four income-statement rows recorded as the group consolidated income statement. |
| 20/12/2026 | Caldwells Limited, Prod223_4303_00038559_20260331 (test) | 8 | Balance-sheet values taken from the company-only statement although a consolidated balance sheet is presented; income-statement rows mislabelled as company-only. Identified in the error analysis after the final test run. | Corrected to the consolidated balance sheet: total assets less current liabilities 4,962,909 / 5,306,151; net assets 3,899,037 / 4,538,532. The extractor was not changed. Scores under the original labels are kept in `results/evaluation/test/v1/scores_before_label_correction_20261219/`; the fusion minus table-only difference was +0.010 under both versions. |

