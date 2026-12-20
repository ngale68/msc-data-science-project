# Discovery corpus audit summary

- Generated: 2026-12-20 16:23
- Input folder: `/Users/nga/Documents/MSc Data Science/Year 2/03 MSc Project/Main Project/msc-data-science-project/data/discovery/Discovery Corpus`
- Filings audited: 400
- Distinct companies: 400

## Provisional screening status

| Status | Filings |
|---|---|
| eligible | 374 |
| review | 26 |
| exclude | 0 |

## Reasons flagged

| Reason | Filings |
|---|---|
| llp_rules_apply | 10 |
| charity_rules_apply | 6 |
| non_gbp_currency | 6 |
| dormant_wording | 4 |
| no_target_metric_row_found | 1 |

## Reporting year (filename)

| Year | Filings |
|---|---|
| 2025 | 279 |
| 2026 | 121 |

## Target metric coverage (non-excluded filings, n = 400)

| Metric | Filings with labelled row + number | Filings with iXBRL tag |
|---|---|---|
| turnover | 246 (62%) | 111 (28%) |
| profit_before_tax | 201 (50%) | 178 (44%) |
| total_assets_less_current_liabilities | 351 (88%) | 359 (90%) |
| net_assets | 392 (98%) | 395 (99%) |

## Filing structure (non-excluded filings)

| Feature | Filings |
|---|---|
| has_balance_sheet | 400 |
| has_profit_and_loss | 371 |
| has_statement_of_financial_activities | 6 |
| has_cash_flow | 206 |
| has_changes_in_equity | 181 |
| has_directors_report | 183 |
| has_strategic_report | 172 |
| has_auditor_report | 146 |
| has_notes | 370 |
| signal_dormant | 4 |
| signal_pl_omitted | 65 |
| signal_section_408 | 41 |
| signal_micro_entity | 27 |
| signal_small_companies_regime | 251 |
| signal_audit_exemption | 213 |
| signal_charity | 6 |
| signal_llp | 10 |
| signal_group_accounts | 157 |
| signal_restated | 29 |
| positioned_layout | 181 |

Statuses are screening aids only; confirm each decision against the filing and `corpus_selection.md`.
