# Evaluation results - test split, baseline

- Filings: 60; gold records (present): 332
- Gold statuses (document x metric): {'present': 168, 'not_disclosed_exempt': 62, 'not_found': 4, 'not_applicable_charity': 6}
- Bootstrap: 10000 document-level resamples, seed 20260921

## Complete-record results

| System | Gold | Predicted | TP | FP | FN | Precision | Recall | Micro-F1 | 95% CI | Macro-F1 |
|---|---|---|---|---|---|---|---|---|---|---|
| Table-only | 332 | 3 | 3 | 0 | 329 | 1.000 | 0.009 | 0.018 | [0.000, 0.057] | 0.024 |
| Text-only | 332 | 0 | 0 | 0 | 332 | 0.000 | 0.000 | 0.000 | [0.000, 0.000] | 0.000 |
| Fusion | 332 | 3 | 3 | 0 | 329 | 1.000 | 0.009 | 0.018 | [0.000, 0.057] | 0.024 |

## Paired differences in micro-F1

| Comparison | Observed | 95% CI |
|---|---|---|
| fusion minus table | +0.000 | [+0.000, +0.000] |
| fusion minus text | +0.018 | [+0.000, +0.057] |
| table minus text | +0.018 | [+0.000, +0.057] |

## Per-metric F1

| Metric | Gold | Table-only | Text-only | Fusion |
|---|---|---|---|---|
| turnover | 49 | 0.040 (1/1) | 0.000 (0/0) | 0.040 (1/1) |
| profit_before_tax | 51 | 0.038 (1/1) | 0.000 (0/0) | 0.038 (1/1) |
| total_assets_less_current_liabilities | 113 | 0.000 (0/0) | 0.000 (0/0) | 0.000 (0/0) |
| net_assets | 119 | 0.017 (1/1) | 0.000 (0/0) | 0.017 (1/1) |

Cells show F1 (TP / predicted).

## Why gold records were missed (false negatives)

| Cause | Table-only | Text-only | Fusion |
|---|---|---|---|
| candidate_wrong_value_and_period | 2 | 20 | 17 |
| no_candidate_for_metric | 132 | 304 | 114 |
| value_found_period_missing | 167 | 8 | 170 |
| value_found_period_year_only | 28 | 0 | 28 |

## False-positive causes

| Cause | Table-only | Text-only | Fusion |
|---|---|---|---|

## Candidates withheld as incomplete (abstentions)

| System | Incomplete candidates |
|---|---|
| Table-only | 272 |
| Text-only | 14 |
| Fusion | 286 |
