# Evaluation results - development split, baseline

- Filings: 40; gold records (present): 221
- Gold statuses (document x metric): {'present': 113, 'not_applicable_charity': 6, 'not_disclosed_exempt': 36, 'not_found': 5}
- Bootstrap: 10000 document-level resamples, seed 20260921

## Complete-record results

| System | Gold | Predicted | TP | FP | FN | Precision | Recall | Micro-F1 | 95% CI | Macro-F1 |
|---|---|---|---|---|---|---|---|---|---|---|
| Table-only | 221 | 4 | 4 | 0 | 217 | 1.000 | 0.018 | 0.036 | [0.000, 0.110] | 0.054 |
| Text-only | 221 | 0 | 0 | 0 | 221 | 0.000 | 0.000 | 0.000 | [0.000, 0.000] | 0.000 |
| Fusion | 221 | 4 | 4 | 0 | 217 | 1.000 | 0.018 | 0.036 | [0.000, 0.110] | 0.054 |

## Paired differences in micro-F1

| Comparison | Observed | 95% CI |
|---|---|---|
| fusion minus table | +0.000 | [+0.000, +0.000] |
| fusion minus text | +0.036 | [+0.000, +0.110] |
| table minus text | +0.036 | [+0.000, +0.110] |

## Per-metric F1

| Metric | Gold | Table-only | Text-only | Fusion |
|---|---|---|---|---|
| turnover | 35 | 0.108 (2/2) | 0.000 (0/0) | 0.108 (2/2) |
| profit_before_tax | 35 | 0.108 (2/2) | 0.000 (0/0) | 0.108 (2/2) |
| total_assets_less_current_liabilities | 73 | 0.000 (0/0) | 0.000 (0/0) | 0.000 (0/0) |
| net_assets | 78 | 0.000 (0/0) | 0.000 (0/0) | 0.000 (0/0) |

Cells show F1 (TP / predicted).

## Why gold records were missed (false negatives)

| Cause | Table-only | Text-only | Fusion |
|---|---|---|---|
| candidate_wrong_value_and_period | 1 | 12 | 6 |
| no_candidate_for_metric | 54 | 204 | 48 |
| value_found_period_missing | 105 | 5 | 106 |
| value_found_period_year_only | 57 | 0 | 57 |

## False-positive causes

| Cause | Table-only | Text-only | Fusion |
|---|---|---|---|

## Candidates withheld as incomplete (abstentions)

| System | Incomplete candidates |
|---|---|
| Table-only | 290 |
| Text-only | 13 |
| Fusion | 303 |
