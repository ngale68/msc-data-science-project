# Evaluation results - development split

- Filings: 40; gold records (present): 222
- Gold statuses (document x metric): {'present': 114, 'not_applicable_charity': 6, 'not_disclosed_exempt': 36, 'not_found': 4}
- Bootstrap: 2000 document-level resamples, seed 20260921

## Complete-record results

| System | Gold | Predicted | TP | FP | FN | Precision | Recall | Micro-F1 | 95% CI | Macro-F1 |
|---|---|---|---|---|---|---|---|---|---|---|
| Table-only | 222 | 187 | 181 | 6 | 41 | 0.968 | 0.815 | 0.885 | [0.818, 0.941] | 0.877 |
| Text-only | 222 | 40 | 34 | 6 | 188 | 0.850 | 0.153 | 0.260 | [0.173, 0.347] | 0.276 |
| Fusion | 222 | 192 | 184 | 8 | 38 | 0.958 | 0.829 | 0.889 | [0.824, 0.942] | 0.879 |

## Paired differences in micro-F1

| Comparison | Observed | 95% CI |
|---|---|---|
| fusion minus table | +0.004 | [-0.008, +0.019] |
| fusion minus text | +0.629 | [+0.518, +0.730] |
| table minus text | +0.626 | [+0.506, +0.731] |

## Per-metric F1

| Metric | Gold | Table-only | Text-only | Fusion |
|---|---|---|---|---|
| turnover | 35 | 0.866 (29/32) | 0.566 (15/18) | 0.857 (30/35) |
| profit_before_tax | 35 | 0.844 (27/29) | 0.238 (5/7) | 0.844 (27/29) |
| total_assets_less_current_liabilities | 74 | 0.920 (63/63) | 0.000 (0/0) | 0.920 (63/63) |
| net_assets | 78 | 0.879 (62/63) | 0.301 (14/15) | 0.895 (64/65) |

Cells show F1 (TP / predicted).

## Why gold records were missed (false negatives)

| Cause | Table-only | Text-only | Fusion |
|---|---|---|---|
| candidate_wrong_value_and_period | 23 | 22 | 21 |
| no_candidate_for_metric | 10 | 162 | 10 |
| period_found_wrong_value | 2 | 4 | 2 |
| value_found_period_missing | 6 | 0 | 5 |

## False-positive causes

| Cause | Table-only | Text-only | Fusion |
|---|---|---|---|
| fp_on_non_present_status | 0 | 1 | 1 |
| period_not_in_gold | 2 | 1 | 3 |
| wrong_value_for_gold_period | 4 | 4 | 4 |

## Candidates withheld as incomplete (abstentions)

| System | Incomplete candidates |
|---|---|
| Table-only | 22 |
| Text-only | 0 |
| Fusion | 19 |
