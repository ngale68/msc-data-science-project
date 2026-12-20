# Candidate schema and scorer

Files (copy into your repo with the same paths):

- `src/accx/schema.py`: the `Candidate` dataclass and JSONL read/write. The table, text and fusion systems all write this format.
- `score.py`: scores one predictions JSONL against the gold CSV. Commit it before the first test-set run.
- `scripts/make_dummy_predictions.py`: builds dummy predictions from the development gold with planted errors.
- `tests/`: 21 unit tests and a 3-document gold fixture in your real column layout.

Standard library only (pytest for the tests). Python 3.10+.

## Run

```bash
python -m pytest -q
python scripts/make_dummy_predictions.py --gold data/gold/gold_standard.csv --out results/dev/dummy.jsonl
python score.py --gold data/gold/gold_standard.csv --pred results/dev/dummy.jsonl --out-dir results/dev/score_dummy
```

Compare `report.json` with `dummy.expected.json`. You should get:
TP = correct + text_rounded + duplicate; FP = sign + scale + wrong_period + duplicate + spurious; FN = missed + sign + scale + wrong_period.

The test split is refused unless you pass `--allow-test` and `score.py` has no uncommitted changes.

## Matching rule

A record is correct when (document_id, metric, period_end), unit and sign all match, and
|pred - gold| <= max(abs_tol, 0.5 x stated precision). Stated precision is worked out from the prediction's
`raw_value` and `scale` (so "£6.98m" gets ±£5,000). `--strict` turns the precision allowance off for a sensitivity check.
