# Multimodal Extraction of Financial Metrics from UK Companies House Annual Accounts

**MSc Data Science**

**Author:** Nga Le  
**Supervisor:** Tingting Han  

**School of Computing and Mathematical Sciences**  
**Birkbeck, University of London**

**September 2026**

**Word count (excluding Abstract, References and Appendices):** 3,538

---

## Declaration

I, Nga Le, declare that the work carried out and reported on by this document and the contents of this document, titled *Multimodal Extraction of Financial Metrics from UK Companies House Annual Accounts*, and accompanying artefacts, except for where attributed to other sources by way of citations within the body of this document and listed under the References section of this document, is formed of my own original work, which has never before been produced for any other purpose, and has been created solely as part of delivery of MSc Data Science for or under supervision of Tingting Han.

All information in this document and accompanying artefacts has been obtained and presented in accordance with the relevant ethical conduct and academic rules.

## Cover Page and Word Limit

I confirm that the submission has a cover/title page with the following information: Title of Project; Title of your Programme of Study; Your name; School of Computing and Mathematical Sciences, Birkbeck, University of London; Word count.

I understand that work exceeding the specified word limit (excluding references and appendices) will incur a penalty of 10 marks under the Presentation criterion, capping the maximum mark for Presentation at 10 out of 20, in accordance with the marking criteria and the allocation of marks to each component of the submission as outlined in the Project Guidance, project briefings, and the Proposal and Report Marking Criteria documents available on Moodle.

## Academic Integrity and Use of AI Tools Declaration

I confirm that I have read and understood the sections on plagiarism in the College Policy on Assessment Offences. I declare that this work is entirely my own. Any contributions from others or assistance obtained through AI software have been fully acknowledged.

I also grant permission for my report to be submitted to the plagiarism detection database used by the College, and for it to be checked through plagiarism detection software, search engines, or meta-search tools.

## Abstract

UK company annual accounts contain important financial information in both structured financial statements and narrative disclosures. Although many filings are available as inline XBRL (iXBRL), reliable downstream extraction remains difficult because companies use different labels, units, reporting periods, templates and disclosure practices. Approaches that rely mainly on tables can preserve row-column relationships but may miss useful information in the surrounding text, while text-based methods can capture narrative context but lose the structure of financial statements.

This project tests whether combining visible financial-statement tables and narrative text improves the extraction of selected financial metrics. Narrative is expected mainly to resolve labels, units, periods and accounting context; it may supply a value only when one is explicitly stated in prose. Table-only and text-only baselines will be compared with an interpretable fusion method that aligns metric, value, unit and period. Here, “multimodal” refers specifically to using tabular and narrative evidence from the same annual account, rather than image or visual-layout information.

The performance of the combined approach will be compared with table-only and text-only baselines using a manually verified gold-standard dataset. The study will assess whether combining table and narrative evidence improves extraction accuracy and examine cases where the additional evidence is most useful or where it introduces limitations.

## Contents

1. [Introduction](#1-introduction)
2. [Background Research and Critical Review](#2-background-research-and-critical-review)
3. [Problem Definition and Research Questions](#3-problem-definition-and-research-questions)
4. [Methodology and System Design](#4-methodology-and-system-design)
5. [Implementation, Evaluation and Validity](#5-implementation-evaluation-and-validity)
6. [Planning, Risks and Fallback Strategy](#6-planning-risks-and-fallback-strategy)
7. [Conclusion](#7-conclusion)
8. [References](#references)

## 1. Introduction

Financial metrics in annual accounts are not presented as isolated numbers. Their meaning depends on the associated label, reporting period, unit and location within the document. Automated extraction must therefore recover a complete record, not simply identify a monetary value. This is difficult in UK Companies House filings because equivalent concepts may use different labels, financial statements may contain several comparative columns, units may be stated at section level, and relevant context may appear in notes or narrative disclosures (El-Haj et al., 2014).

This project focuses on annual accounts filed with Companies House in the UK. The Companies House Free Accounts Data Product provides machine-readable filings in XBRL and inline XBRL (iXBRL) formats, making these documents suitable for large-scale computational analysis (Companies House, n.d.). These formats improve machine access, but downstream extraction remains difficult because iXBRL preserves an HTML presentation whose structure can vary between filings.

The project investigates whether combining tables and narrative text improves extraction. Financial statements remain the expected primary source of values. Narrative notes and text are tested mainly as context for labels, units, periods, definitions, exceptional items and restatements; only explicit metric-value statements become an additional source of values. This makes the contribution of narrative evidence measurable without assuming that narrative text routinely repeats statement values.

Figure 1 illustrates this dual structure using turnover. The statement of comprehensive income provides the reported value and its financial-statement context, while the accompanying narrative or accounting-policy disclosure provides additional information on how turnover is treated or defined. The two sections therefore contribute different but complementary evidence to the extraction process.

*Figure 1 — Example of structured and narrative evidence within a Companies House iXBRL annual account.*  
*Adapted from an illustrative Companies House filing for Lincoln City Football Club Company Limited, year ended 30 June 2024.*

> **[Image placeholder: Figure 1]**

## 2. Background Research and Critical Review

### 2.1 Document structure and machine-readable reporting

Annual reports are highly structured documents, but their structure can vary considerably between companies and filings. El-Haj et al. (2014) demonstrate the value of identifying different sections within UK financial reports, particularly for separating financial statements, notes and narrative content before further analysis. However, section detection alone does not address the relationships between rows and columns in financial statements, differences in accounting labels, or cases where the same financial fact appears in more than one place.

XBRL supports machine-readable reporting, while iXBRL embeds tagged facts in human-readable HTML. Research has identified continuing issues with taxonomy extensions, inconsistent tagging, data quality, comparability, contexts and units (Müller-Wickop, Schultz and Nüttgens, 2013; Perdana, Robb and Rohde, 2015; Hoitash, Hoitash and Morris, 2021; Amirul, Jaafar and Azmi, 2022). More recent work has focused on extracting and aligning financial information directly from iXBRL filings.

Aavang et al. (2026) introduce HiFi-KPI, a large dataset of earnings-filing text linked to iXBRL taxonomies and evaluate KPI and structured extraction. Their results show that structured extraction is harder than classification, with reporting dates a particular source of errors. Wang et al. (2025) also examine financial entity extraction and taxonomy-based concept alignment across narrative text and tables, highlighting the difficulty of distinguishing closely related financial concepts. These studies show that extracting a complete financial fact requires more than identifying a numerical value or matching a label, as the surrounding context and reporting period can affect the correct record.

However, they focus mainly on taxonomy-based extraction and alignment rather than comparing visible table and narrative evidence in UK Companies House accounts. This supports evaluating complete metric-value-unit-period records, while keeping XBRL tags for gold-standard validation rather than using them in the primary prediction systems.

### 2.2 Financial NLP and table extraction

Financial reporting uses specialised terminology, abbreviations and expressions whose meaning can depend on the surrounding context. FinBERT-MRC treats financial named-entity recognition as a machine reading comprehension task and reports strong results on Chinese financial and administrative datasets (Zhang and Zhang, 2023). The study illustrates the potential benefits of adapting NLP methods to financial language, although its language, datasets, and task differ from extracting financial information from UK annual accounts. Named-entity recognition alone is also not enough to identify the correct value, unit and reporting period for a metric.

The text component of this project therefore needs to combine entity or pattern detection with rules that consider relationships and surrounding context.

Table extraction provides a different type of information by preserving row labels, column headers, comparative periods and other relationships that can be lost when a table is converted to plain text. Balsiger et al. (2024) examine the use of large language models to extract information from tables in annual financial reports, reflecting growing interest in this area. Given the limited annotated sample, a deterministic or lightweight table parser is more practical than an end-to-end large model and should be easier to reproduce and investigate.

However, information needed to interpret a table, such as the reporting unit, alternative terminology or an explanation of a figure, may appear elsewhere in the document. This creates a clear case for combining table evidence with information from the surrounding text.

### 2.3 Document AI and hybrid financial reasoning

Document AI models such as LayoutLM and LayoutLMv3 combine text with information about document layout and visual structure (Xu et al., 2020; Huang et al., 2022). This matters for financial accounts because a value’s position within a table can affect its meaning. However, these models would require document rendering, appropriate training data, and more computational resources than a parser working directly with the existing HTML structure. They are therefore relevant alternatives but are not the most practical primary approach for this project.

FinQA and TAT-QA better support combining different types of financial evidence. Both datasets include questions that may require information from tables, accompanying text, or a combination of the two (Chen et al., 2021; Zhu et al., 2021). However, their focus is numerical question answering rather than extracting and normalising financial records. They also do not specifically evaluate heterogeneous UK iXBRL filings. The results therefore cannot be transferred directly to this project, but they support the idea that tables and narrative text can provide complementary information.

### 2.4 Research gap, alternatives and contribution

The literature suggests three main gaps relevant to this project:

- **Task gap:** existing hybrid financial benchmarks mainly focus on question answering and numerical reasoning, rather than extracting structured and normalised financial records.
- **Domain gap:** research on UK Companies House iXBRL accounts is limited, and differences in filing structure and reporting practices may affect extraction.
- **Evaluation gap:** limited research compares table-only, text-only, and combined approaches using the same held-out filings, particularly when a prediction must identify the correct metric, value, unit, and reporting period.

Several approaches could address the task:

- A **table-only system** would provide clear structural rules but could miss useful information in narrative disclosures.
- A **text-only system** could identify information in notes and other prose but would lose some of the relationships represented by table structure.
- An **end-to-end document model** could capture interactions between text and layout but would require more annotated data and computing resources.
- Direct retrieval of XBRL-tagged facts would be efficient but would place greater emphasis on taxonomy coverage and tag interpretation than on extracting information from the visible accounts.

The project therefore uses a **modular approach** in which table and text components generate separate candidates before combining their results. This makes the individual components easier to inspect and compare, while also allowing table-only, text-only and fused versions to be evaluated under the same conditions. The approach is intended to be feasible with a modest manually verified dataset while still meaningfully testing whether combining the two evidence sources improves extraction.

The project will contribute three things:

1. A documented schema and manually verified evaluation set for the selected financial metrics.
2. A controlled comparison of table-only, text-only and fused extraction systems using company-separated test documents.
3. An error analysis examining when narrative evidence improves extraction, provides duplicate information or conflicts with evidence from the financial statements.

## 3. Problem Definition and Research Questions

### 3.1 Problem statement

This project focuses on extracting and normalising selected financial metrics from electronically filed UK annual accounts, where differences in labels, units, reporting periods and document structure can make automated extraction difficult. The project investigates whether combining structured and narrative evidence improves extraction compared with using either source independently.

### 3.2 Aim and objectives

The project aims to develop and evaluate an interpretable pipeline that combines table parsing and narrative-text analysis to extract selected financial metrics from UK Companies House annual accounts.

The project will:

- Inspect a sample of iXBRL filings and establish clear criteria for which filings can be included in the study.
- Carry out a feasibility audit to identify candidate metrics that occur frequently enough in both tables and narrative or notes to support a meaningful comparison.
- Define and quality-check a gold-standard record schema.
- Implement table-only and text-only baseline systems, with each baseline restricted to its respective source of information.
- Implement a transparent fusion method and, if annotation volume allows, test a lightweight learned ranking approach.
- Evaluate all systems on the same held-out filings using complete-record metrics, uncertainty estimates and error analysis.
- Document exclusions, limitations, reproducibility decisions and the use of XBRL metadata.

### 3.3 Research questions

- **RQ1:** Does combining table and narrative evidence improve financial metric extraction compared with using tables or narrative text alone?
- **RQ2:** Which financial metrics benefit most from combining the two sources, and when does the narrative evidence duplicate or conflict with the information in the tables?
- **RQ3:** What types of errors remain after combining the two sources, particularly in identifying the correct metric, value, unit, reporting period and comparative column?

### 3.4 Requirements and Scope

The system will use both tables and narrative text to identify the selected financial metrics and their corresponding values, units and reporting periods. It will also retain the source of each extracted record so results can be checked and compared across approaches. The extraction process should be reproducible and transparent.

The initial scope contains four metrics:

- Turnover/revenue
- Profit before tax
- Total assets less current liabilities
- Net assets

These metrics were selected because they are expected to appear in primary financial statements across most eligible filings, while providing variation in label forms, units and reporting contexts. The feasibility check will confirm that each metric occurs in at least 25% of eligible development filings and yields at least 20 target records in the development set; otherwise, the metric will be replaced or removed.

The project will focus on a small set of selected financial metrics rather than attempting to cover all accounting concepts. It will use electronically filed iXBRL/HTML accounts and will not include scanned historical accounts or financial forecasting. The results will therefore not be intended to represent all Companies House filings.

## 4. Methodology and System Design

### 4.1 Research design

The project will use an experimental comparative methodology with an iterative development approach. This is appropriate because the main research question is whether combining table and narrative information improves extraction performance compared with table-only and text-only approaches. The same filings and evaluation set will be used for all approaches, making it possible to compare their performance and assess the contribution of each source.

### 4.2 Data source and sampling

The primary data source will be the Companies House Free Accounts Data Product (Companies House, n.d.). The project will use electronically filed annual accounts available in XBRL or iXBRL format.

The discovery corpus will contain approximately 250–400 eligible filings, with 80–100 selected for manual annotation. The annotated sample will be selected from the eligible discovery corpus using stratified sampling, with strata based on reporting year and filing structure where feasible, to avoid over-representing any particular type of filing. Around 30–40 filings will be used for development and 50–60 for the frozen test set.

Eligible filings must have usable iXBRL/HTML, identifiable reporting periods and coverage of the selected metrics. The sample will include different companies, reporting years and filing structures where possible.

All filings from the same company will be kept in the same split. The test set will be selected and frozen before refining extraction rules, dictionaries or fusion weights, and its labels will not be used during development. Exclusions and the final numbers of companies, filings and records in each split will be reported.

The results will be interpreted as applying to the electronically filed accounts included in the dataset rather than to all Companies House accounts.

### 4.3 Annotation and quality control

The project will define a target schema containing the document identifier, normalised metric label, raw label, raw value, normalised value, unit, reporting period, source type and source reference. The main evaluation unit will be a complete record consisting of the metric, value, unit and reporting period. A record will only be counted as fully correct when all four elements have been extracted and normalised correctly.

The annotation guide will be piloted and revised using development filings only. It will cover synonyms, comparative years, duplicates, missing values, unit conversion, narrative evidence and conflicts. The company-separated test set will then be frozen for model development. Minor corrections to test labels will be allowed during the quality checks, but once these checks are complete, the test labels will not be changed or used to refine rules, dictionaries, thresholds or fusion logic.

Approximately 20% of the annotated filings will undergo an independent second-pass check to identify inconsistencies before completing the remaining annotations. Disagreements will be resolved by referring to the annotation guide and, where necessary, reviewing the original filing and applying the predefined rules consistently. The final evaluation set will record both the number of filings and the number of target records available for evaluation.

### 4.4 Experimental systems and information access

The proposed system has three components:

1. A table-processing stream.
2. A narrative-text stream.
3. An interpretable fusion layer.

The two extraction streams will operate independently before aligning candidate records. The fusion layer will reconcile candidates using metric labels, units, reporting periods and extraction confidence.

The table stream will extract information from visible financial statement tables while preserving row labels, headers, units, hierarchy and comparative columns. The narrative stream will process the visible notes and other narrative text using financial dictionaries, patterns and, where useful, a finance-adapted language model. Its main purpose is to provide context for metric names, units, reporting periods, definitions and accounting treatments. Where the narrative explicitly states a value, it can also identify this as a separate metric-value-unit-period record.

Both streams will use the same record structure, making it possible to trace contextual evidence, duplicate values and any conflicts separately.

*Figure 2: Proposed system architecture*

> **[Image placeholder: Figure 2]**

Fusion will initially use explicit reconciliation rules. Candidate values will be matched by normalised metric and reporting period, then assessed based on source reliability, label matching, unit consistency and agreement between values. Where sources agree, this will strengthen the record, while conflicts will be retained for further analysis rather than being silently overwritten. If the labelled development sample is large enough, a simple ranking approach may also be tested to determine which extracted value is the most reliable. This would be an optional extension and would not be necessary for completing the project.

| System | Visible tables | Narrative/notes | XBRL concept labels | XBRL metadata |
|---|---:|---:|---:|---:|
| Table-only | Yes | No | No | No in primary prediction |
| Text-only | No | Yes | No | No in primary prediction |
| Fusion | Yes | Yes | No | No in primary prediction |
| Optional tag-assisted benchmark | Defined separately | Defined separately | Yes | Yes |

*Table 1. Information available to each experimental system. XBRL may be consulted for gold-standard validation but is separated from the primary prediction task.*

## 5. Implementation, Evaluation and Validity

### 5.1 Implementation

Python will be used for the main implementation. The project is expected to use:

- `pandas` to handle extracted records
- `BeautifulSoup` or `lxml` to parse HTML
- Regular expressions and `spaCy` for text-based rules
- `transformers` if a language-model component is included
- `scikit-learn` for any lightweight ranking model
- Git for version control

PySpark will be considered only if the initial inspection of the filings shows the dataset is large enough to warrant it; it is not needed for the main evaluation.

### 5.2 Evaluation

The primary measures will be micro-averaged complete-record precision, recall and F1. A record counts as correct only when the metric, value, unit, and reporting period all match the gold standard. Macro-F1 will also be reported across the four metrics, along with per-metric and field-level results. Equivalence rules for formatting, signs and unit scaling will be fixed before test evaluation.

All systems will be tested on the same documents, allowing direct comparison of results. Bootstrap intervals at document level will be used to estimate uncertainty around F1 and the difference between systems, depending on the final size of the test set. Results will report both the size of any improvement and the uncertainty around it, rather than treating a small numerical difference as meaningful on its own.

The analysis will then consider whether combining table and narrative evidence improves extraction overall, and which types of metrics and filings benefit most from the combined approach.

### 5.3 Error analysis and threats to validity

Errors will be grouped into categories such as:

- Label normalisation
- Incorrect values
- Unit conversion
- Reporting period
- Comparative-column selection
- Section segmentation
- Duplicate evidence
- Conflicts between tables and text

False positives and false negatives will be reviewed for each system. This will help answer RQ2 and RQ3 and should also show whether the overall results hide differences between individual metrics.

Several potential sources of bias exist in the evaluation. These include inconsistencies in the manual annotations, changes to extraction rules based on examples from the development data, and accidental use of XBRL labels by the main extraction systems. To reduce these risks, the annotation guidance and evaluation criteria will be fixed in advance, companies will be kept separate between development and testing, and each system will have access to the information set out in Table 1.

The results will also have limited generalisability because the study uses a defined set of metrics and eligibility criteria. The project will therefore report the proportion of filings that meet the criteria, the reasons for excluding filings and the main characteristics of the dataset. Complete-record F1 will be the main measure, with field-level results and provenance checks providing additional detail.

## 6. Planning, Risks and Fallback Strategy

### 6.1 Project schedule

| Weeks | Main activity | Output |
|---|---|---|
| 1–2 | Scope, literature review and filing inspection | Final protocol and eligibility rules |
| 3–4 | Feasibility audit, sampling and schema | Metric set and annotation guide |
| 5–6 | Pre-processing and table baseline | Reproducible table pipeline |
| 7–8 | Gold-standard annotation and quality checks | Frozen development/test labels |
| 9–10 | Text baseline | Text candidate extractor |
| 11–12 | Fusion, ablation and refinement | Rule-based fusion; optional ranking model |
| 13–14 | Evaluation and error analysis | Paired results and validity analysis |
| 15–16 | Writing, supervisor feedback and final checks | Completed dissertation and artefacts |

*Table 2 — Sixteen-week project schedule*

### 6.2 Risks and mitigation

| Risk | Impact | Mitigation |
|---|---|---|
| Narrative contains few exact target values | High | Use the feasibility audit to revise the metric set and distinguish contextual from value evidence. |
| Filing heterogeneity is greater than expected | High | Apply objective eligibility rules, log exclusions and report the eligible-document rate. |
| XBRL metadata confounds the comparison | High | Enforce Table 1 and keep any tag-assisted benchmark separate. |
| Annotation takes longer than planned | Medium | Pilot early, focus on a stratified held-out subset and preserve the core record fields. |
| Fusion gives little improvement | High | Treat this as a valid result and explain it through ablation and error analysis. |
| Learned fusion is not feasible | Medium | Use the predefined rule-based reconciliation as the primary fusion method. |
| Unit or period normalisation remains difficult | High | Use explicit validation rules and dedicated diagnostic categories. |

### 6.3 Fallback strategy

Fallback decisions will follow these rules:

- After the week 3–4 audit, a metric with fewer than 20 development records or appearing in fewer than 25% of eligible development filings will be replaced or removed.
- If fewer than four metrics meet these criteria, the best-represented three will form the core study, provided they support sufficient evaluation.
- Expansion beyond four metrics will only be considered if the main pipeline is working and the frozen test set can still be evaluated reliably.
- The core deliverable is a table, narrative and rule-based fusion system. If rule-based fusion is not working by the end of week 12, it will be simplified to deterministic agreement and conflict flags.
- A learned ranker will only be attempted if there is enough development data for company-separated validation; otherwise, it will be omitted.
- If fusion is still not practical, the annotated development and test sets and the comparison of table-only and text-only baselines will remain as the main experimental contribution.

## 7. Conclusion

This project investigates whether combining structured table evidence with narrative text can improve the extraction of selected financial metrics from UK Companies House annual accounts. It will test whether narrative evidence adds useful context or additional value and identify the main errors that remain.

The project is deliberately focused on a small set of metrics and uses a modular approach rather than a more complex end-to-end document model. This makes the work more manageable for an MSc project while still allowing a clear comparison between table, text and combined approaches.

The results should show whether narrative evidence improves extraction, where it provides little additional value, and what types of errors remain.

## References

Aavang, R.T., Rizzi, G., Tjalk-Bøggild, R., Iolov, A., Zhang, M. and Bjerva, J. (2026) ‘HiFi-KPI: A Dataset for Hierarchical KPI Extraction from Earnings Filings’, in *Proceedings of the Fifteenth Language Resources and Evaluation Conference*, pp. 441–455. Available at: https://doi.org/10.63317/2nbsp7zzfb3g

Amirul, S.M., Jaafar, N.I. and Azmi, A.A.C. (2022) ‘Two decades of XBRL: a science mapping of research trends and future research agenda’, *Quality & Quantity*, 56, pp. 2301–2324. Available at: https://doi.org/10.1007/s11135-021-01225-4

Balsiger, D., Dimmler, H.-R., Egger-Horstmann, S. and Hanne, T. (2024) ‘Assessing large language models used for extracting table information from annual financial reports’, *Computers*, 13, 257. Available at: https://doi.org/10.3390/computers13100257

Chen, Z., Chen, W., Smiley, C., Shah, S., Borova, I., Langdon, D., Moussa, R., Beane, M., Huang, T.-H., Routledge, B. and Wang, W.Y. (2021) ‘FinQA: a dataset of numerical reasoning over financial data’, in *Proceedings of the 2021 Conference on Empirical Methods in Natural Language Processing*. Online and Punta Cana, Dominican Republic: Association for Computational Linguistics, pp. 3697–3711. Available at: https://aclanthology.org/2021.emnlp-main.300/

Companies House (n.d.) *Free Accounts Data Product*. Available at: https://download.companieshouse.gov.uk/en_accountsdata.html

El-Haj, M., Rayson, P., Young, S. and Walker, M. (2014) ‘Detecting document structure in a very large corpus of UK financial reports’, in *Proceedings of the Ninth International Conference on Language Resources and Evaluation (LREC’14)*. Reykjavik, Iceland, pp. 1335–1338. Available at: https://aclanthology.org/L14-1348/

Huang, Y., Lv, T., Cui, L., Lu, Y. and Wei, F. (2022) ‘LayoutLMv3: Pre-training for Document AI with Unified Text and Image Masking’, in *Proceedings of the 30th ACM International Conference on Multimedia (MM ’22)*, pp. 4083–4091. Association for Computing Machinery, New York, NY, USA. Available at: https://doi.org/10.1145/3503161.3548112

Hoitash, R., Hoitash, U. and Morris, L. (2021) ‘eXtensible Business Reporting Language (XBRL): a review and implications for future research’, *Auditing: A Journal of Practice & Theory*, 40(2), pp. 107–132. Available at: https://doi.org/10.2308/AJPT-2019-517

Müller-Wickop, N., Schultz, M. and Nüttgens, M. (2013) ‘XBRL: impacts, issues and future research directions’, in Rabhi, F.A. and Gomber, P. (eds.) *Enterprise Applications and Services in the Finance Industry*. Berlin, Heidelberg: Springer, pp. 112–130. Available at: https://doi.org/10.1007/978-3-642-36219-4_7

Perdana, A., Robb, A. and Rohde, F. (2015) ‘An integrative review and synthesis of XBRL research in academic journals’, *Journal of Information Systems*, 29(1), pp. 115–153. Available at: https://doi.org/10.2308/isys-50884

Wang, Y., Ren, Y., Qian, L., Peng, X., Wang, K., Han, Y., Feng, D., Liu, X.-Y., Huang, J. and Xie, Q. (2025) ‘FinTagging: an LLM-ready benchmark for extracting and structuring financial information’, arXiv preprint arXiv:2505.20650. Available at: https://arxiv.org/abs/2505.20650

Xu, Y., Li, M., Cui, L., Huang, S., Wei, F. and Zhou, M. (2020) ‘LayoutLM: pre-training of text and layout for document image understanding’, in *Proceedings of the 26th ACM SIGKDD International Conference on Knowledge Discovery & Data Mining*. New York: ACM, pp. 1192–1200. Available at: https://dl.acm.org/doi/10.1145/3394486.3403172

Zhang, Y. and Zhang, H. (2023) ‘FinBERT–MRC: Financial Named Entity Recognition Using BERT under the Machine Reading Comprehension Paradigm’, *Neural Processing Letters*, 55(6), pp. 7393–7413. Available at: https://doi.org/10.1007/s11063-023-11266-5

Zhu, F., Lei, W., Huang, Y., Wang, C., Zhang, S., Lv, J., Feng, F. and Chua, T.-S. (2021) ‘TAT-QA: a question answering benchmark on a hybrid of tabular and textual content in finance’, in *Proceedings of the 59th Annual Meeting of the Association for Computational Linguistics and the 11th International Joint Conference on Natural Language Processing (Volume 1: Long Papers)*. Online: Association for Computational Linguistics, pp. 3277–3287. Available at: https://aclanthology.org/2021.acl-long.254/
