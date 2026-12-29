# Evaluation results - test split

- Filings: 60; gold records (present): 332
- Gold statuses (document x metric): {'present': 168, 'not_disclosed_exempt': 62, 'not_found': 4, 'not_applicable_charity': 6}
- Bootstrap: 10000 document-level resamples, seed 20260921

## Complete-record results

| System | Gold | Predicted | TP | FP | FN | Precision | Recall | Micro-F1 | 95% CI | Macro-F1 |
|---|---|---|---|---|---|---|---|---|---|---|
| Table-only | 332 | 255 | 242 | 13 | 90 | 0.949 | 0.729 | 0.825 | [0.761, 0.883] | 0.827 |
| Text-only | 332 | 30 | 23 | 7 | 309 | 0.767 | 0.069 | 0.127 | [0.061, 0.195] | 0.151 |
| Fusion | 332 | 262 | 248 | 14 | 84 | 0.947 | 0.747 | 0.835 | [0.772, 0.890] | 0.842 |

## Paired differences in micro-F1

| Comparison | Observed | 95% CI |
|---|---|---|
| fusion minus table | +0.010 | [+0.001, +0.024] |
| fusion minus text | +0.708 | [+0.623, +0.792] |
| table minus text | +0.697 | [+0.603, +0.788] |

## Per-metric F1

| Metric | Gold | Table-only | Text-only | Fusion |
|---|---|---|---|---|
| turnover | 49 | 0.824 (35/36) | 0.300 (9/11) | 0.851 (37/38) |
| profit_before_tax | 51 | 0.841 (37/37) | 0.164 (5/10) | 0.870 (40/41) |
| total_assets_less_current_liabilities | 113 | 0.810 (81/87) | 0.000 (0/0) | 0.810 (81/87) |
| net_assets | 119 | 0.832 (89/95) | 0.141 (9/9) | 0.837 (90/96) |

Cells show F1 (TP / predicted).

## Why gold records were missed (false negatives)

| Cause | Table-only | Text-only | Fusion |
|---|---|---|---|
| candidate_wrong_value_and_period | 52 | 17 | 47 |
| no_candidate_for_metric | 16 | 283 | 14 |
| period_found_wrong_value | 6 | 7 | 7 |
| value_found_period_missing | 8 | 0 | 8 |
| value_found_wrong_period | 8 | 2 | 8 |

## False-positive causes

| Cause | Table-only | Text-only | Fusion |
|---|---|---|---|
| period_not_in_gold | 5 | 0 | 5 |
| wrong_value_for_gold_period | 8 | 7 | 9 |

## Candidates withheld as incomplete (abstentions)

| System | Incomplete candidates |
|---|---|
| Table-only | 16 |
| Text-only | 0 |
| Fusion | 16 |
