# Archive

Files that are not part of the final report, moved here on 20 December 2026.
Paths below mirror their original location in the project root.

The main `requirements.txt` covers the current project. Some archived scripts
also use `pandas` and `lxml`; the archived tests use `pytest`. Install these
separately if needed:

```bash
python -m pip install pandas lxml pytest
```

| Archived path | What it is |
|---|---|
| Proposal.md | Project proposal (submitted separately) |
| README_scoring.md, score.py, src/score.py | Superseded scorer; replaced by src/evaluation/score.py |
| src/make_dummy_predictions.py | Dummy-prediction generator for the superseded scorer |
| tests/test_score.py, tests/fixtures/ | Legacy tests for the superseded scorer (needed pytest) |
| src/annotation/select_gold_sample.py | Sample-drawing script not used for the final gold sample |
| src/annotation/prefill_gold_standard.py | Gold pre-fill script from the same superseded workflow |
| results/feasibility/discovery_corpus_audit.csv, discovery_metric_evidence.csv | Outputs of the earlier audit script; replaced by discovery_audit.csv |
| results/baseline/ | Early single-filing prototype output |
| report/MSc-Dissertation_v2.md, v3.md | Early Markdown drafts of the dissertation |
| data/annotations/backup/ | Pre-correction copies of the gold file and annotation guide; README_20261220_before_shielded.md logs the P.M.D. Group and Caldwells corrections |
| results/evaluation/test/scores_before_*, results/evaluation/development/scores_before_* | Scores from before the gold labels were corrected |
