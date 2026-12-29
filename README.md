# Multimodal Extraction of Financial Metrics from UK Companies House Annual Accounts

MSc Data Science project, Birkbeck, University of London.

## What this project does

UK companies file their annual accounts with Companies House, many of them as HTML/iXBRL documents. The key figures appear in financial statement tables, and sometimes in the narrative text as well. This project extracts four of those figures automatically and tests whether using both sources works better than using one.

**Research question:** Does combining table and narrative evidence improve the extraction of selected financial metrics compared with table-only and text-only approaches?

**Target metrics:** turnover, profit before tax, total assets less current liabilities, and net assets.

**Answer in brief:** On the 60 test filings, combining the two sources gave a small improvement over tables alone (micro-F1 0.848 against 0.838). Text alone found very little (0.127).

## How it works

Three rule-based systems are compared. All of them read only the visible filing: hidden content is removed first, and XBRL tags are not used to make predictions.

| System | What it does |
|---|---|
| Table-only | Reads statement rows from HTML tables and from positioned page layouts, then works out the period and unit from the headings |
| Text-only | Reads narrative paragraphs and looks for an amount stated with a metric name |
| Fusion | Starts from the table records, then uses the narrative to fill gaps and to flag agreement or conflict |

The extractor is `src/extract_financial_metrics.py`.

## Data

| Item | Location | Contents |
|---|---|---|
| Discovery corpus | `data/discovery/Discovery Corpus/` | 400 filings used for the feasibility audit |
| Gold-standard filings | `data/annotations/Gold Standard Sample/` | 100 filings from 100 companies |
| Gold labels | `data/annotations/gold_standard_template.csv` | 672 hand-labelled rows, of which 553 have a value to find |
| Annotation guide | `data/annotations/README.md` | Labelling rules |

The gold standard is split by company:

- **Development:** 40 filings, 221 records. Used to develop the rules.
- **Test:** 60 filings, 332 records. Used for scoring only, not for developing the rules.

## How results are scored

A prediction counts as correct only if the metric, value, unit and reporting period all match the gold record. The main measure is micro-F1, with 95% confidence intervals from resampling whole filings (bootstrap). Precision, recall, macro-F1, per-metric scores and error causes are also reported.

## Results

Test split (60 filings, 332 gold records):

| System | Precision | Recall | Micro-F1 | 95% CI |
|---|---|---|---|---|
| Table-only | 0.965 | 0.741 | 0.838 | 0.780 to 0.890 |
| Text-only | 0.767 | 0.069 | 0.127 | 0.061 to 0.195 |
| Fusion | 0.962 | 0.759 | 0.848 | 0.792 to 0.898 |

Fusion minus table-only is +0.010 (95% CI +0.001 to +0.023): fusion found six more correct records (252 against 246) and made one more error (10 against 9).

Full results are in `results/evaluation/test/results_summary.md`.

## Reproduce the results step by step

The commands are for macOS or Linux. Run them all from the project folder, in order.

The scripts overwrite the saved files in `results/`, so use a fresh clone. Step 7 then uses Git to show whether anything changed.

### Step 1. Get the project

```bash
git clone https://github.com/ngale68/msc-data-science-project.git
cd msc-data-science-project
```

### Step 2. Set up Python

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The results were produced with Python 3.14. Beautiful Soup is the only extra package these steps need. See `archive/README.md` for dependencies used only by archived work.

### Step 3. Run the tests

```bash
python -m unittest discover -s tests
```

Expected: `Ran 82 tests` followed by `OK`. `ResourceWarning` messages can be ignored.

### Step 4. Rebuild the corpus audit (optional)

This step describes the data. It does not affect the scores.

```bash
python src/preprocessing/discovery_audit.py --overwrite
python src/annotation/mark_gold_standard.py --overwrite
```

The first command audits the 400 discovery filings. The second marks which of them are in the gold standard. Both write to `results/feasibility/`.

The gold labels were created by hand, so no script regenerates them.

### Step 5. Reproduce the development results

```bash
python src/evaluation/run_systems.py --split development
python src/evaluation/score.py --split development --bootstrap 2000
```

Expected micro-F1: table-only 0.882, text-only 0.261, fusion 0.886.

### Step 6. Reproduce the test results

```bash
python src/evaluation/run_systems.py --split test
python src/evaluation/score.py --split test --bootstrap 10000
```

Expected micro-F1: table-only 0.838, text-only 0.127, fusion 0.848.

Keep the `--bootstrap` values as shown. A different number of resamples changes the confidence intervals slightly, but not the scores.

### Step 7. Check that nothing changed

```bash
git status --short results/evaluation
```

Expected: no output, which means every evaluation file matches the saved version exactly. The random seed is fixed in `configs/project.yml`.

If you ran Step 4, `git status --short` will also list `discovery_audit_summary.md` and `gold_standard_profile.md`, because they record the run date and folder path.

### Try a single filing

```bash
python src/extract_financial_metrics.py "data/annotations/Gold Standard Sample/Prod223_4300_00246071_20251231.html"
```

This prints the table-only, text-only and fusion candidates as JSON.

## Output files

Steps 5 and 6 write to `results/evaluation/development/` and `results/evaluation/test/`:

| File | Contents |
|---|---|
| `results_summary.md` | Readable summary of all scores: start here |
| `scores.json` | The same scores in machine-readable form |
| `per_metric.csv` | Scores for each metric |
| `false_negatives.csv`, `false_positives.csv` | Every error, with its cause |
| `predictions_*.jsonl` | Complete records that were scored |
| `incomplete_*.jsonl` | Candidates withheld because something was missing, such as the period or unit |
| `raw/` | All candidates found in each filing |
| `run_manifest.json` | Record of the run |

Scores from before the gold labels were corrected, including one test filing corrected after the final run, are in `archive/results/evaluation/`.

## Project structure

```
configs/                          project settings and random seed
data/discovery/                   400-filing discovery corpus
data/annotations/                 gold-standard filings, labels and guide
src/extract_financial_metrics.py  the extractor (table, text and fusion)
src/evaluation/                   runs and scores the systems
src/preprocessing/                corpus audit
src/annotation/                   gold-standard marking and profile
src/accx/                         shared record format
results/feasibility/              corpus audit and gold-standard profile
results/evaluation/               outputs for both splits
tests/                            automated tests
archive/                          earlier work, baseline results, the frozen
                                  19 December 2026 code and the evaluation log
corpus_selection.md               how filings were screened
```
