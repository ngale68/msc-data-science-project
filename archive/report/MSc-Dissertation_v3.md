# Multimodal Extraction of Financial Metrics from UK Companies House Annual Accounts

Nga Le

MSc Data Science

School of Computing and Mathematical Sciences, Birkbeck, University of London

Supervisor: Tingting Han

December 2026

Word count: [UPDATE BEFORE SUBMISSION] (excluding cover page, table of contents, tables, figures, references and appendices)

GitHub repository: [INSERT REPOSITORY LINK]

# Abstract

UK annual accounts report financial information in both structured statements and narrative disclosures. Although electronically filed accounts are available in inline XBRL (iXBRL), variation in labels, units, reporting periods and page layout complicates the extraction of comparable financial records. This study investigates whether combining visible financial-statement tables with narrative text improves the extraction of four metrics (turnover, profit before tax, total assets less current liabilities and net assets) from UK Companies House accounts. Independent table and narrative extractors were built and combined through transparent, rule-based fusion; embedded XBRL tags were excluded from prediction. A discovery corpus of 400 filings was audited and 100 filings from 100 companies were manually annotated, giving a development set of 40 filings and a frozen test set of 60 filings containing 332 target records. Evaluation required metric, value, unit and reporting period to be jointly correct. On the test set, fusion achieved a complete-record micro-F1 of 0.835 (95% CI 0.772–0.890), compared with 0.825 for table-only and 0.127 for text-only extraction; the paired gain of fusion over table-only was +0.010 (95% CI +0.001 to +0.024). All of the gain came from six narrative values for metrics missing from the tables, and fusion did not overturn any correct table record. [ADD ONE OR TWO SENTENCES: your interpretation and the main contribution.]

# 1. Introduction, Background and Motivation

## 1.1 Background

Financial metrics in annual accounts are not presented as isolated numbers. Their meaning depends on the associated label, reporting period, unit and location within the document. Automated extraction must therefore recover a complete record, rather than merely identify a monetary value. This is difficult in UK Companies House filings because equivalent concepts may use different labels, financial statements may contain several comparative columns, units may be stated at section level, and relevant context may appear in notes or narrative disclosures (El-Haj et al., 2014).

This study focuses on annual accounts filed with Companies House in the United Kingdom. The Companies House Free Accounts Data Product provides electronically filed financial information in XBRL and inline XBRL (iXBRL) formats (Companies House, n.d.). While these formats improve machine access, iXBRL retains a human-readable HTML presentation whose structure may differ between filings. The presence of machine-readable tags does not itself resolve the task of extracting reliable records from the visible accounts. Research on XBRL has identified continuing challenges relating to contexts, units, taxonomy extensions and comparability (Müller-Wickop, Schultz and Nüttgens, 2013; Hoitash, Hoitash and Morris, 2021).

Financial statements are expected to provide the primary numerical evidence. Narrative notes and disclosures may supply information about definitions, accounting treatments, units, periods, exceptional items or restatements. They should not be assumed to repeat the values reported in statements. Where a narrative explicitly states a metric and amount, however, it can also provide an independently extractable record. The distinction between contextual and value-bearing evidence is central to this research.

A useful illustration is the turnover example included in the original proposal, drawn from the 2024 accounts of Lincoln City Football Club Company Limited. The statement of comprehensive income presents turnover in a comparative financial-statement format, whereas the accounting policy note describes the activities and recognition principles underlying that figure. The table and narrative do not perform the same function: the former establishes the reported amount and period, while the latter helps explain the financial concept. This distinction motivates an evaluation that separates direct value extraction from contextual enrichment. The original example can be retained as Figure 1, with the source and year attributed as in the proposal.

For computational analysis, the central issue is preserving the relationship between an extracted value and the context that gives it meaning. A parser might correctly detect a number but assign it to the previous year, or interpret a figure shown in thousands as a value in pounds. Both errors would produce a misleading record despite successful number recognition. The chosen output therefore requires a normalised metric, value, unit and period, with the original label and source reference retained for checking.

## 1.2 Motivation and research opportunity

The practical motivation is the potential to transform heterogeneous financial accounts into structured data that can be checked, compared and analysed. A consistent record must preserve not only the extracted amount but also the accounting concept and the year to which it relates. Mistaking a comparative figure for the current year, or treating a value reported in thousands as an unscaled amount, can materially alter the resulting dataset. Reliable provenance is equally important: an extracted record should be traceable to the source table or narrative passage.

The research motivation concerns the relative value of different information sources. A table parser can preserve row–column relationships but may miss context expressed elsewhere. A narrative extractor may identify financial terminology and explanatory text while losing the structural relationships encoded by a table. Financial question-answering research such as FinQA and TAT-QA demonstrates the relevance of mixed financial evidence, although those tasks differ from extracting complete records (Chen et al., 2021; Zhu et al., 2021). The present study asks whether combining evidence improves a narrower, measurable extraction task rather than assuming that more information will necessarily improve performance.

This creates a focused opportunity for an MSc data science experiment. The question is not whether an increasingly complex model can read annual reports in general, but whether a second evidence source produces measurable improvements under controlled conditions. A modular comparison makes it possible to distinguish gains from contextual clarification, gains from explicit narrative values, and losses caused by incorrectly matched or conflicting information. The resulting evidence could inform future choices between a transparent parser and more data-intensive document-understanding methods without requiring those alternatives to be implemented within the core scope.

## 1.3 Research direction and contribution

The project investigates four metrics: turnover, profit before tax, total assets less current liabilities and net assets. These concepts were chosen because they appear in primary financial statements while varying in terminology and reporting context; their final inclusion was confirmed by the feasibility audit described in Chapter 4. The system uses independent table and narrative streams, followed by an interpretable fusion layer that aligns candidates by metric, period, unit and value.

The contribution is threefold: a documented schema and manually verified evaluation set of 100 filings; a controlled comparison of table-only, text-only and fused extraction on company-separated filings; and an analysis of when narrative evidence adds to, duplicates or conflicts with tabular information. The study did not assume that a hybrid system would be superior, and a null result would also have clarified the role of narrative evidence.

The study also distinguishes its contribution from direct retrieval of embedded XBRL facts. Permitting taxonomy tags as inputs would change the task and undermine a fair comparison, so all prediction systems used only the visible content of each filing, with the access rules set out in Chapter 4.

# 2. Background Research and Critical Review

## 2.1 Document structure and machine-readable reporting

Annual reports are highly structured documents, but their structure can vary considerably between companies and filings. El-Haj et al. (2014) demonstrate the value of identifying different sections within UK financial reports, particularly for separating financial statements, notes and narrative content before further analysis. However, section detection alone does not address the relationships between rows and columns in financial statements, differences in accounting labels, or cases where the same financial fact appears in more than one place.

XBRL supports machine-readable reporting, while iXBRL embeds tagged facts in human-readable HTML. Research has identified continuing issues with taxonomy extensions, inconsistent tagging, data quality, comparability, contexts and units (Müller-Wickop, Schultz and Nüttgens, 2013; Perdana, Robb and Rohde, 2015; Hoitash, Hoitash and Morris, 2021; Amirul, Jaafar and Azmi, 2022). More recent work has focused on extracting and aligning financial information directly from iXBRL filings. Aavang et al. (2026) introduce HiFi-KPI, a large dataset of earnings-filing text linked to iXBRL taxonomies and evaluate KPI and structured extraction. Their results show that structured extraction is harder than classification, with reporting dates a particular source of errors. Wang et al. (2025) also examine financial entity extraction and taxonomy-based concept alignment across narrative text and tables, highlighting the difficulty of distinguishing closely related financial concepts. These studies show that extracting a complete financial fact requires more than identifying a numerical value or matching a label, as the surrounding context and reporting period can affect the correct record. However, they focus mainly on taxonomy-based extraction and alignment rather than comparing visible table and narrative evidence in UK Companies House accounts. This supports evaluating complete metric-value-unit-period records, while keeping XBRL tags for gold-standard validation rather than using them in the primary prediction systems.

An important architectural distinction is that XBRL-tag retrieval and visible-content extraction involve different information access for both task definition and validity. A tag-assisted system may obtain concept identifiers, values and periods directly from metadata, while a visible-content system must infer these relationships from tables or prose. Such systems answer different questions and should not be treated as equivalent baselines. The present study consequently reserves XBRL metadata for gold-standard checks and any separately labelled tag-assisted benchmark. This also reduces the risk that the proposed fusion model appears accurate because it has access to information unavailable to the table-only and narrative-only systems.

These recent studies are especially useful because they show why classification, numerical detection and complete structured extraction should not be conflated (Aavang et al., 2026; Wang et al., 2025). Their corpora, taxonomy conventions and target outputs nevertheless differ from selected UK Companies House records. Their published scores cannot be transferred directly to this study. The relevant methodological implication is to require correct metric, value, unit and period jointly and then analyse the individual fields when a record fails.

## 2.2 Financial NLP and table extraction

Financial reporting uses specialised terminology, abbreviations and expressions whose meaning can depend on the surrounding context. FinBERT-MRC treats financial named-entity recognition as a machine reading comprehension task and reports strong results on Chinese financial and administrative datasets (Zhang and Zhang, 2023). The study illustrates the potential benefits of adapting NLP methods to financial language, although its language, datasets, and task differ from extracting financial information from UK annual accounts. Named-entity recognition alone is also not enough to identify the correct value, unit and reporting period for a metric. The text component of this project therefore needs to combine entity or pattern detection with rules that consider relationships and surrounding context.

Table extraction provides a different type of information by preserving row labels, column headers, comparative periods and other relationships that can be lost when a table is converted to plain text. Balsiger et al. (2024) examine the use of large language models to extract information from tables in annual financial reports, reflecting growing interest in this area. Given the limited annotated sample, a deterministic or lightweight table parser is more practical than an end-to-end large model and should be easier to reproduce and investigate. However, information needed to interpret a table, such as the reporting unit, alternative terminology or an explanation of a figure, may appear elsewhere in the document. This creates a clear case for combining table evidence with information from the surrounding text.

In methodological terms, a dictionary or pattern-based narrative extractor is relatively transparent and feasible with limited annotation, but it may miss paraphrases and long-range context. A finance-adapted transformer could represent contextual language more flexibly, although its benefits depend on training data, domain fit and how extracted entities are linked to values and periods. FinBERT-MRC provides evidence for contextual financial entity recognition, not direct evidence that a transformer can recover complete UK statutory-account records (Zhang and Zhang, 2023). A modular narrative baseline therefore offers a testable starting point; any learned model should be evaluated as an additional component rather than assumed to improve the result.

For tables, HTML parsing can preserve row–column associations without rendering the document, whereas layout-aware models must infer relationships from spatial or visual signals. LLM-based table extraction can be more flexible when structures vary, but requires careful checking for omitted values, period mismatches and inconsistent outputs. Balsiger et al. (2024) investigate financial table questions rather than exhaustive extraction of a predefined set of records. This task difference limits direct performance comparisons. The study should therefore evaluate its own table parser on held-out filings, recording both incorrect extracted records and cases where the required table or row is not found.

## 2.3 Document AI and hybrid financial reasoning

Document AI models such as LayoutLM and LayoutLMv3 combine text with information about document layout and visual structure (Xu et al., 2020; Huang et al., 2022). This matters for financial accounts because a value's position within a table can affect its meaning. However, these models would require document rendering, appropriate training data, and more computational resources than a parser working directly with the existing HTML structure. They are therefore relevant alternatives but are not the most practical primary approach for this project.

FinQA and TAT-QA better support combining different types of financial evidence. Both datasets include questions that may require information from tables, accompanying text, or a combination of the two (Chen et al., 2021; Zhu et al., 2021). However, their focus is numerical question answering rather than extracting and normalising financial records. They also do not specifically evaluate heterogeneous UK iXBRL filings. The results therefore cannot be transferred directly to this project, but they support the idea that tables and narrative text can provide complementary information.

The financial reasoning literature also supports the idea that financial questions may require both tables and text (Chen et al., 2021; Zhu et al., 2021). However, selecting evidence for a question and calculating an answer differs from systematically extracting every target metric and assigning its unit and year. Their benchmark performance should therefore not be compared numerically with complete-record F1 from this study. A further risk is that narrative disclosures refer to adjusted or differently scoped figures. Fusion should distinguish narrative context, explicit narrative values, duplicate evidence and genuine conflicts rather than treating all additional text as confirmation.

An additional distinction concerns where each architecture obtains its evidence. LayoutLM-based models learn representations of text and page geometry, whereas FinQA and TAT-QA focus on selecting financial evidence and performing numerical operations over it (Xu et al., 2020; Huang et al., 2022; Chen et al., 2021; Zhu et al., 2021). The former is most relevant when visual relationships need reconstruction; the latter when an answer must be derived from multiple facts. Neither directly resolves the present task of exhaustively assigning predefined metrics to values, units and reporting years. This limits the relevance of their published performance scores while preserving their value as architectural alternatives.

The choice also depends on the available annotation. Training a layout-aware or reasoning model for this task would require examples linking each target metric to the correct evidence and period, not merely labelled pages or questions. A lightweight HTML parser avoids this training requirement but may fail on malformed or unusual tables. The comparison should therefore be framed around input assumptions, supervision and error visibility, rather than treating model complexity as a proxy for quality.

## 2.4 Research gap, alternatives and contribution

The literature suggests three main gaps relevant to this project. The first is a task gap: existing hybrid financial benchmarks mainly focus on question answering and numerical reasoning, rather than extracting structured and normalised financial records. The second is a domain gap: research on UK Companies House iXBRL accounts is limited, and differences in filing structure and reporting practices may affect extraction. The third is an evaluation gap: limited research compares table-only, text-only, and combined approaches using the same held-out filings, particularly when a prediction must identify the correct metric, value, unit, and reporting period.

Several approaches could address the task. A table-only system would provide clear structural rules but could miss useful information in narrative disclosures. A text-only system could identify information in notes and other prose but would lose some of the relationships represented by table structure. An endto-end document model could capture interactions between text and layout but would require more annotated data and computing resources. Direct retrieval of XBRL-tagged facts would be efficient but would place greater emphasis on taxonomy coverage and tag interpretation than on extracting information from the visible accounts.

The project therefore uses a modular approach in which table and text components generate separate candidates before combining their results. This makes the individual components easier to inspect and compare, while also allowing table-only, text-only and fused versions to be evaluated under the same conditions. The approach is intended to be feasible with a modest manually verified dataset while still meaningfully testing whether combining the two evidence sources improves extraction.

Taken together, the reviewed approaches involve more than a simple accuracy-versus-complexity trade-off. Rule-based HTML parsing is auditable but sensitive to inconsistent labels and markup; text extraction captures context but can lose table relationships; layout-aware transformers can exploit visual structure but require additional preprocessing; LLMs can interpret varied presentations but raise consistency and verification questions; taxonomy-driven systems offer explicit concept links but rely on tag coverage and correct context interpretation. These are distinct input assumptions and output tasks, so published benchmark scores do not establish a universal ranking. For the selected UK iXBRL setting and modest annotated sample, independently testable table and narrative streams with transparent fusion provide a proportionate design.

This does not imply that financial researchers have never combined tables and text. FinQA and TAT-QA already do so for numerical reasoning. Rather, the unanswered question in this setting is whether narrative evidence adds measurable value when extracting complete metric–value–unit–period records from visible UK Companies House accounts, compared with using each source alone. The experiment should test both positive and negative contributions of fusion. A null improvement would still be informative if accompanied by per-metric results and error analysis showing when narrative evidence is redundant or conflicts with statement values.

These considerations support three specific evaluation choices: identical company-separated test filings for all systems; complete-record precision, recall and F1 rather than isolated number detection; and diagnostic analysis of label, value, unit, period and comparative-column errors. The source available to each system must remain explicit, and test labels must not be used to refine extraction or fusion rules. These controls make the proposed comparison more persuasive than a single end-to-end accuracy score.

## Table 2.1: Architectural alternatives and their limitations

| Approach | Potential advantage | Limitation / task fit |
|----|----|----|
| HTML/rule-based table parsing | Transparent, exploits iXBRL HTML | Brittle across labels and table formats |
| Dictionary or NLP narrative extraction | Adds context, alternative terms and explicit prose values | May confuse periods, scopes or related metrics |
| Layout-aware transformers | Models text and visual layout | Additional rendering, training and computation |
| LLM-based table interpretation | Flexible for variable layouts | Reproducibility and completeness require evaluation |
| Taxonomy/tag-assisted extraction | Direct concept and period metadata | Different task; keep separate from primary baselines |
| Modular fusion (proposed) | Independent baselines and auditable alignment | Can add incorrect or conflicting candidates |

The architecture selection follows from these differences in evidence access and evaluation. Separate table and narrative streams allow the study to measure whether text supplies a missing record, clarifies an ambiguous unit or period, or merely repeats a statement value. A monolithic model could also combine these signals, but it would make the contribution of each source harder to isolate without additional ablation experiments. Modular fusion therefore supports the specific research question as well as the practical constraints of a modest annotated sample.

This design also requires explicit safeguards. Candidate alignment should check metric identity, reporting period and unit before treating two values as corroboration; adjusted or differently scoped narrative figures should be retained as conflicts rather than silently replacing statement values. A comparison of complete-record F1, per-metric outcomes and conflict cases can establish whether any improvement comes from genuine complementary evidence. If fusion adds false positives or produces no improvement, that result remains informative about the limits of narrative enrichment in the selected filing population.

# 3. Problem Definition, Aims and Objectives

## 3.1 Problem statement

The task is to extract and normalise selected financial metrics from electronically filed UK annual accounts. Differences in accounting labels, numerical scales, reporting periods, document structures and the distribution of evidence across tables and narrative text complicate automated extraction. The research problem is whether the use of both visible information sources produces more reliable complete records than either source alone.

For this study, a complete record consists of a normalised metric identifier, numerical value, unit and reporting period. Document identity and source provenance are retained as supporting fields. This formulation is deliberately stricter than number detection: a correct amount assigned to the wrong period or metric does not constitute a correct record. The prediction task used visible financial statement tables and/or visible narrative disclosures, depending on the experimental condition. Embedded XBRL facts were not used as prediction inputs.

The problem can be expressed as a mapping from an eligible filing to a set of records, each represented by (metric, value, unit, reporting period). For a particular filing, the system must decide which visible evidence supports each field and whether multiple mentions represent the same fact. A value that matches numerically but belongs to a different year or accounting concept must be treated as incorrect. This strict formulation ensures that the research evaluates information extraction rather than isolated pattern matching.

## 3.2 Aim and objectives

The aim is to develop and evaluate an interpretable pipeline that combines table parsing and narrative-text analysis to extract selected financial metrics from UK Companies House annual accounts. The objectives are to inspect electronically filed accounts and define eligibility criteria; conduct a feasibility audit of candidate metrics; construct and quality-check a gold-standard schema; implement independent table-only and text-only baselines; design a transparent fusion method; compare systems on held-out filings; and analyse errors, uncertainty, exclusions and reproducibility.

These objectives define both a software deliverable and an empirical research contribution. A functioning extractor alone would not establish whether narrative evidence is useful. Conversely, a controlled comparison requires extraction systems with clearly defined and enforced information access. The objectives therefore link technical development directly to evaluation.

## 3.3 Research questions

RQ1. Does combining table and narrative evidence improve financial metric extraction compared with using tables or narrative text alone?

RQ2. Which financial metrics benefit most from combining the two sources, and when does narrative evidence duplicate or conflict with information in the tables?

RQ3. What errors remain after combining the sources, particularly in metric identification, value, unit, reporting period and comparative-column selection?

## 3.4 Functional and non-functional requirements

The system requirements translate the research questions into observable behaviours. Functional requirements cover ingestion, segmentation, extraction, normalisation, alignment and provenance. Non-functional requirements address transparency, repeatability, separation of information sources and test-set integrity. These requirements were validated using unit tests and end-to-end evaluation rather than asserted.

| ID | Requirement | Verification |
|----|----|----|
| FR1 | Read eligible iXBRL/HTML filings and retain document identifiers | Parsing success and exclusion log |
| FR2 | Separate visible statement tables from narrative/notes | Section-level inspection tests |
| FR3 | Produce candidate metric, value, unit and period fields from each permitted stream | Schema validation and worked examples |
| FR4 | Normalise labels, signs, units and reporting periods | Unit tests against predefined cases |
| FR5 | Align, reconcile and flag duplicate/conflicting candidates | Fusion decision tests |
| FR6 | Preserve source reference and extraction route | Provenance audit |
| NFR1 | Reproducible runs and frozen evaluation definitions | Versioned configuration and repeat execution |
| NFR2 | No XBRL metadata in primary prediction | Input-access checks |
| NFR3 | No tuning on frozen test labels | Split and development log |

The requirements also separate software verification from empirical performance. Parsing a document successfully shows that its HTML can be processed, not that its financial values were interpreted correctly. Unit tests therefore checked deterministic behaviours such as period resolution, scaling and note-reference removal, while the held-out evaluation measured end-to-end accuracy. Provenance was retained so that false positives could be adjudicated and narrative support could be inspected.

Acceptance criteria were fixed before final testing. Each emitted record had to conform to the common schema, carry a resolvable source reference and identify its extraction route. A candidate missing a required field was withheld as an abstention rather than emitted. Each experimental condition was restricted to its permitted evidence, so that an apparent fusion gain could not arise from unreported access to XBRL metadata.

## 3.5 Scope and feasibility criteria

The initial target set comprised turnover/revenue, profit before tax, total assets and net assets. Following the feasibility audit, and with the supervisor's agreement, total assets was replaced by total assets less current liabilities, which is reported on the face of the balance sheet in the Companies Act formats used by the sampled filings. The proposal specified that a metric had to appear in at least 25% of eligible development filings and yield at least 20 target records in the development set; a metric failing either criterion would be replaced or removed, and if fewer than four qualified, the best-represented three would form the core study.

The project excluded scanned historical accounts and financial forecasting. Its conclusions concern the selected metrics and eligible electronic filings rather than all UK company accounts. The use of the term “multimodal” is restricted here to combining table and narrative evidence; it does not imply an image-language model.

The feasibility thresholds reduced the risk of drawing conclusions from metrics with too few development examples; they were not performance targets. All four metrics met both thresholds in the development set (turnover appeared in 18 of 40 filings with 35 records, profit before tax in 18 with 35, total assets less current liabilities in 38 with 74, and net assets in 40 with 78), so no metric was removed before the frozen test evaluation.

# 4. Research Methodology and System Design

## 4.1 Research design

The study adopted a controlled comparative experimental design with iterative development. The independent variable was the evidence available to the extractor: visible tables, narrative text, or both. The dependent outcomes were complete-record precision, recall and F1, supplemented by per-metric results and error-cause diagnostics. All three systems were evaluated against the same manually verified records on the same held-out filings, so differences in document composition could not be mistaken for differences in extraction capability.

The study was also a development study, because the extraction components and fusion rules had to be built. Development iterations used the development set only, and the frozen test set was reserved for the final comparison. This separation matters because even simple dictionaries and thresholds can overfit when adjusted in response to test examples.

This design creates counterfactual comparisons. The table-only system estimates performance when only statement structure is available, the text-only system estimates what can be recovered from prose, and fusion tests the incremental contribution of using both. A paired analysis on identical filings is important because document difficulty varies with layout, reporting year and terminology.

## 4.2 Data acquisition, eligibility and sampling

The data source was the Companies House Free Accounts Data Product (Companies House, n.d.). A discovery corpus of 400 iXBRL filings from 400 distinct companies was assembled, with reporting periods ending in 2025 (279 filings) and 2026 (121 filings). A purpose-built audit script parsed each filing and recorded file identity, checksum, parsing outcome, layout type, reporting period, statement and report sections present, regime signals (for example audit exemption, section 408 exemption, charity or LLP rules) and the presence of each target metric as a labelled row with a number and as an iXBRL tag.

All 400 filings parsed successfully. Under the screening rules, 374 were eligible and 26 were flagged for manual review: 10 for LLP rules, 6 for charity rules, 6 for non-sterling currency, 4 for dormant-company wording and 1 with no target metric row. No filing was excluded outright. Net assets (98% of filings) and total assets less current liabilities (88%) were widely present, while turnover (62%) and profit before tax (50%) were less common, reflecting small-company filings that omit the profit and loss account.

The gold-standard sample of 100 filings was matched to the discovery corpus by checksum. Of these, 89 were eligible and 11 had review flags; 53 used absolutely positioned page layouts rather than HTML tables, 46 contained group accounts and 46 claimed audit exemption. The sample was divided into 40 development and 60 test filings, with each company appearing in only one split.

| Dataset stage                | Proposed target          | Final value |
|------------------------------|--------------------------|-------------|
| Discovery corpus             | 250–400 eligible filings | 400 audited (374 eligible, 26 for review; 400 companies) |
| Manually annotated sample    | 80–100 filings           | 100 filings (89 eligible, 11 review) |
| Development set              | 30–40 filings            | 40 filings, 222 present records |
| Frozen test set              | 50–60 filings            | 60 filings, 332 present records |
| Companies and target records | Report both              | 100 companies, no overlap between splits; 672 annotated rows, 554 present |

The annotated 100 filings were drawn before the remaining discovery filings were assembled, the reverse of the order envisaged in the proposal. The audit was therefore used to profile the gold sample against the wider corpus rather than to stratify its selection. [CHECK AND ADJUST: how the 100 filings were originally chosen.]

## 4.3 Gold-standard annotation and quality assurance

Each gold row recorded the document and company identifiers, normalised metric, annotation status, raw label, raw value, normalised value, unit, period text, period type, period start and end, source section, source reference and an evidence quote. The primary evaluation tuple was (metric, value, unit, period end). One row was recorded for each metric and period, giving 672 rows across the 100 filings.

The annotation status separated genuine values from explained absences. Of the 672 rows, 554 were *present*, 98 were *not_disclosed_exempt* (typically a profit and loss account omitted under the small-companies regime), 12 were *not_applicable_charity* and 8 were *not_found*. All 554 present values were located in financial-statement tables. Where a filing contained both group and company statements, the annotation guide specified the group statements as the source. Most present records came from company-only statements (for example, 325 from company-only statements of financial position), with group statements contributing the remainder.

The proposal planned an independent second-pass check of about 20% of filings. Only three filings (six rows) received a recorded second-pass check, and none of these checks changed a value. [CHECK: who performed the second pass, and whether more checks can be completed.] XBRL tags were consulted during annotation as a cross-check but not treated as ground truth. During development, one development filing was found where the gold balance-sheet values came from the company-only statement although group statements were present; this is recorded as a possible annotation inconsistency rather than corrected silently. Test labels were not altered after the test evaluation.

## 4.4 System architecture and information access

The architecture comprised preprocessing, two independent evidence streams, fusion and evaluation. Preprocessing removed all hidden content and iXBRL header and hidden sections, leaving only the visible document. The table stream read statement rows, their column headings and the statement heading text immediately above them. The narrative stream read prose blocks of at least eight words. Both streams emitted candidates using the same record schema, so their outputs could be compared and their fusion traced.

| System     | Visible statement rows and headings | Narrative prose | XBRL tags in prediction |
|------------|-------------------------------------|-----------------|-------------------------|
| Table-only | Yes                                 | No              | No                      |
| Text-only  | No                                  | Yes             | No                      |
| Fusion     | Yes                                 | Yes             | No                      |

The table-only system was permitted to read the heading text directly above a statement (for example "Profit and loss account for the year ended 31 December 2025"), because the period and unit of a statement are normally stated there. Prose found inside table cells, such as strategic report text laid out in a table, was treated as narrative. No tag-assisted benchmark was built.

Each candidate carried a source type and a source reference, so a numerical record extracted from prose could be distinguished from a table record. Fusion flags recorded whether a narrative value agreed or conflicted with a table value, and whether a period or unit had been taken from text. These flags made it possible to separate the two routes by which narrative evidence could change the result: clarifying an incomplete table candidate, or supplying a new value.

## 4.5 Candidate alignment and fusion

Fusion used deterministic reconciliation rules defined on development data only. It started from the table candidates. A table candidate lacking a unit could take its scale from a narrative record with the same metric, period and matching number, or from a currency and scale marker in the surrounding text; a candidate lacking a period could take the filing's main reporting period. Narrative records were added only for metric–period pairs with no complete table record. Where a narrative value matched a table value within rounding tolerance, the record was flagged as agreed; where it differed, it was flagged as a conflict and the table value was kept.

The policy reflects the expectation that statutory statements are the more reliable source for these metrics, while allowing narrative text to fill gaps. The optional learned ranker in the proposal was not built, because 40 development filings were too few for company-separated validation of a learned model, and the rule-based policy kept every decision explainable.

## 4.6 Experimental controls, ethics and reproducibility

The main controls were a company-separated test set, matching rules fixed before testing, equal document access within each condition, and exclusion of XBRL metadata from prediction. An initial baseline (v0) was scored once on the test split before rule development began. All later changes were developed on the development split, and the final extractor (v1) was frozen, checksummed with SHA-256 and run once on the test split. Each run wrote a manifest recording candidate counts and extraction failures; no filing failed to process.

The source material consists of company filings published by Companies House. The study involved no human participants and no personal data beyond names of officers that appear in the public filings, which were not extracted. The dataset manifest, annotation template, configuration file (including the bootstrap seed, 20260921), source code and an observation log of development decisions are held in the project repository so that the evaluation can be repeated.

# 5. System Implementation

## 5.1 Development environment and technology selection

The system was implemented in Python 3.14.5. HTML parsing used Beautiful Soup 4.15.0 with the standard-library parser; all other logic, including the bootstrap, used the Python standard library, which kept the extraction and scoring dependencies minimal. Version control used Git. spaCy, Transformers and scikit-learn were considered in the proposal but not used: the narrative stream relied on dictionaries and patterns, and no learned component was required. The repository separates preprocessing (`src/preprocessing/`), annotation support (`src/annotation/`), the extraction systems (`src/extract_financial_metrics.py` for v0 and `src/extract_financial_metrics_v1.py` for v1) and evaluation (`src/evaluation/run_systems.py` and `src/evaluation/score.py`).

## 5.2 Acquisition and preprocessing pipeline

The discovery audit script read every filing in the discovery folder, computed a SHA-256 checksum and recorded the audit fields described in Section 4.2. A second script matched the 100 gold-standard filings to the audit by checksum and produced a profile of the gold sample. For extraction, each filing was parsed and its hidden content removed, including iXBRL header and hidden sections, elements styled as hidden and scripts. The remaining visible document was converted to text blocks with their positions in document order.

A finding of the audit shaped the pipeline: 53 of the 100 gold filings used absolutely positioned layouts, in which each label and amount is a separate box placed with inline coordinates rather than a cell in an HTML table. In the v0 baseline, such filings produced almost no candidates.

## 5.3 Table extraction component

For positioned layouts, boxes were grouped into visual lines by their vertical coordinate, so that a label box and its amount boxes formed a row; column headings were the boxes above that overlapped each amount horizontally. HTML tables were read row by row. A synonym map linked row labels to the four metrics.

Periods were resolved from the statement heading region, the 4,000 visible characters before the row. The latest "year ended", "period ended" or "as at" date in that region gave the current period end. Where the heading stated a range ("period from 30 December 2024 to 28 December 2025"), the end of the range was used, and the comparative period was taken to end the day before the range began; otherwise it ended one year earlier. This handled 52/53-week years and first-period filings. Year-only column headings were mapped to these dates; where a row had no headings and at most two amounts, the first was taken as current and the second as comparative, following the standard UK presentation order. A short integer directly after a label and before two amounts was treated as a note reference and ignored. Units were taken from the column heading, earlier rows of the same table or markers such as "£" or "£'000" in the heading region. Only the first record per metric and period was kept, because consolidated statements are normally presented before company-only statements.

## 5.4 Narrative extraction component

The narrative stream examined prose blocks of at least eight words. Within each clause, the first currency amount after a metric term was taken as the value, skipping an amount describing a change ("increased by £x") when a later amount was present. A bracketed comparative such as "(2024: £21.7m)" produced a comparative record. The period came from an explicit date in the sentence or, failing that, the filing's main reporting period, defined as the most frequent period end in the document. Scale words such as "m" and "million" were applied to the amount.

## 5.5 Fusion logic and decision trace

Fusion applied the rules in Section 4.5. Each output record carried its source section (table or narrative), source reference, evidence text and flags (`agreed`, `conflict`, `unit_from_text`, `period_from_text`), so every decision could be traced to the filing.

| Condition                                  | Handling                                    | Reason                                   |
|--------------------------------------------|---------------------------------------------|------------------------------------------|
| Narrative and table agree on value         | Keep table record, flag `agreed`            | Avoid duplicate prediction               |
| Table record lacks unit or period          | Take from narrative or filing context, flag | Repair an otherwise incomplete record    |
| Narrative value, no table record           | Add narrative record                        | Recover a value absent from tables       |
| Narrative and table values conflict        | Keep table record, flag `conflict`          | Avoid silent replacement of statutory value |
| Required field still missing               | Withhold as abstention                      | Prevent an unsupported complete record   |

## 5.6 Software verification and implementation record

The repository contains 42 unit tests. Forty-one passed; one legacy test module for an earlier scoring script could not be imported because the pytest package was not installed. The tests cover amount parsing, parentheses as negatives, scaling, label mapping, the discovery audit and, for v1, period resolution (year-end phrases, 52-week ranges, first-period filings and missing periods). Integration was checked by running all three systems over the development filings and confirming that every filing processed, that every complete record satisfied the schema and that no stream read iXBRL tags.

These checks show that the software behaves according to its specification; they do not demonstrate accuracy on unseen accounts, which is reported in Chapter 6. Three difficulties shaped the final architecture: positioned layouts required rows to be rebuilt from coordinates; period columns were often labelled only by year, requiring period resolution from statement headings; and note references next to labels were mistaken for values until they were removed. Moving from v0 to v1 raised development fusion micro-F1 from 0.035 to 0.870.

# 6. Experimental Evaluation and Results

## 6.1 Evaluation design and hypotheses

The three systems were compared on the same 60 frozen test filings. The primary comparison was fusion against the table-only system, because financial statements were expected to be the principal source of values; the text-only system measured what could be recovered from narrative evidence alone. The hypothesis was that narrative evidence could improve some extraction decisions, either by clarifying labels, units or periods or by supplying values absent from the tables. The null possibility was that fusion produced no improvement or added false positives.

All extraction rules were developed on the 40 development filings. The table extractor (version v1) was frozen and its source file checksummed (SHA-256) before the test split was processed, and the test split was scored once. An earlier baseline (v0) had been scored on the test split before development began; its failures were diagnosed only through aggregate cause counts, and all subsequent changes were made and checked on development filings.

## 6.2 Record matching and performance metrics

A gold record was counted only where its annotation status was *present*. A prediction was a true positive when document, metric, period end and unit matched a gold record and the value agreed within half of the stated precision of the source figure. Matching was one-to-one, identical predictions were de-duplicated, and any prediction for a document–metric pair whose gold status was not present (for example, exempt or not applicable) counted as a false positive. Candidates lacking any required field were withheld and treated as abstentions rather than predictions.

Precision is TP/(TP+FP), recall is TP/(TP+FN), and F1 is 2 × precision × recall/(precision + recall). Micro-F1 aggregates records across the test set; macro-F1 is the unweighted mean of the four per-metric F1 scores. Uncertainty was estimated with 10,000 document-level bootstrap resamples (seed 20260921), and differences between systems were estimated on paired resamples of the same filings.

## 6.3 Overall results

The frozen test set contained 60 filings from 60 companies with 332 present gold records, all located in financial-statement tables. Table 6.1 reports the complete-record results.

**Table 6.1: Complete-record results on the frozen test set (n = 60 filings, 332 gold records)**

| System     | Predicted | TP  | FP | FN  | Precision | Recall | Micro-F1 (95% CI)     | Macro-F1 |
|------------|-----------|-----|----|-----|-----------|--------|-----------------------|----------|
| Table-only | 255       | 242 | 13 | 90  | 0.949     | 0.729  | 0.825 (0.761–0.883)   | 0.827    |
| Text-only  | 30        | 23  | 7  | 309 | 0.767     | 0.069  | 0.127 (0.061–0.195)   | 0.151    |
| Fusion     | 262       | 248 | 14 | 84  | 0.947     | 0.747  | 0.835 (0.772–0.890)   | 0.842    |

Fusion produced seven more complete records than the table-only system, six of them correct, raising recall by 1.8 percentage points while precision fell by 0.2 points. The text-only system was precise when it produced a record but recovered fewer than 7% of gold records. Sixteen table candidates were withheld because no reporting period could be resolved; none of the systems failed to process any filing.

## 6.4 Performance by financial metric

**Table 6.2: Per-metric results on the frozen test set (F1, with fusion precision and recall)**

| Metric                                 | Gold | Table-only F1 | Text-only F1 | Fusion F1 | Fusion P | Fusion R |
|----------------------------------------|------|---------------|--------------|-----------|----------|----------|
| Turnover                               | 49   | 0.824         | 0.300        | 0.851     | 0.974    | 0.755    |
| Profit before tax                      | 51   | 0.841         | 0.164        | 0.870     | 0.976    | 0.784    |
| Total assets less current liabilities  | 113  | 0.810         | 0.000        | 0.810     | 0.931    | 0.717    |
| Net assets                             | 119  | 0.832         | 0.141        | 0.837     | 0.938    | 0.756    |

Fusion improved the two profit and loss metrics (turnover +0.027, profit before tax +0.029) and net assets (+0.005), and left total assets less current liabilities unchanged. The text-only system produced no candidates for total assets less current liabilities, which is consistent with this subtotal rarely being stated in prose.

## 6.5 Ablation and uncertainty analysis

The paired bootstrap difference in micro-F1 between fusion and table-only was +0.010 (95% CI +0.001 to +0.024). Both systems exceeded the text-only system by about 0.70 (fusion: +0.708, 95% CI +0.623 to +0.792; table-only: +0.697, 95% CI +0.603 to +0.788).

The fusion policy had two possible routes to improvement: narrative context resolving the period or unit of an incomplete table candidate, and narrative values filling a metric absent from the tables. On the test set the first route did not change any record: no fused record carried a period or unit taken from text, and the 16 period-less table candidates remained unresolved. All six additional true positives came from narrative values. Narrative and table values agreed on 17 records and conflicted on 6; in each conflict the table value was retained.

On the development split, used for rule development, fusion reached a micro-F1 of 0.870 against 0.866 for table-only, a smaller gain than on test.

## 6.6 Error analysis

Compared record by record with the table-only system, fusion confirmed 242 correct table records, repaired six records the table system had missed, and changed no correct table record into an incorrect one. It introduced one new false positive, a narrative profit-before-tax value.

**Table 6.3: Causes of missed gold records (false negatives)**

| Cause                                                 | Table-only | Text-only | Fusion |
|-------------------------------------------------------|------------|-----------|--------|
| Candidate for the metric, but wrong value and period  | 52         | 17        | 47     |
| No candidate for the metric                           | 16         | 283       | 14     |
| Correct value, wrong period                           | 8          | 2         | 8      |
| Correct value, period unresolved (withheld)           | 8          | 0         | 8      |
| Correct period, wrong value                           | 6          | 7         | 7      |

**Table 6.4: Causes of false positives**

| Cause                                       | Table-only | Text-only | Fusion |
|---------------------------------------------|------------|-----------|--------|
| Value differs from gold for the same period | 8          | 7         | 9      |
| Period not present in gold                  | 5          | 0         | 5      |

The largest category of missed records was a candidate whose value and period both disagreed with gold, followed by metrics for which no candidate was produced. \[ADD 2–3 SOURCE EXAMPLES from results/evaluation/test/v1/false_negatives.csv, e.g. a group/company statement choice and a multi-column table.\]

## 6.7 Results summary

On 60 frozen test filings, fusion achieved a complete-record micro-F1 of 0.835 against 0.825 for table-only and 0.127 for text-only. The paired difference between fusion and table-only was small (+0.010) with a confidence interval just above zero. The gain came entirely from six narrative values for metrics missing from the tables; narrative context did not resolve any incomplete table record, and fusion did not overturn any correct table record.

# 7. Discussion and Critical Analysis

## 7.1 Interpreting the contribution of narrative evidence

The central interpretive issue is whether narrative evidence adds information that the table-only system could not reliably recover. If fusion improves complete-record F1, the analysis must establish how that improvement occurred. Contextual clarification of units or periods is a different contribution from extracting additional numerical values in prose. A gain driven by one metric or a small subset of filings should not be described as a general advantage across the whole corpus.

If fusion performs similarly to table-only extraction, this may indicate that primary statements already contain sufficient information for the selected metrics, that the narrative stream contributes mainly duplicate evidence, or that the fusion rules fail to exploit useful context. If fusion performs worse, conflicts, incorrect candidate alignment or narrative references to adjusted figures may be responsible. These possibilities are analytical alternatives, not findings. The final discussion must select among them using the actual results and error examples.

## 7.2 Relationship to previous research

The findings will be interpreted in relation to the literature reviewed in Chapter 2. FinQA and TAT-QA demonstrate that financial reasoning may involve both tables and text, but their question-answering settings differ from complete-record extraction (Chen et al., 2021; Zhu et al., 2021). FinTagging highlights concept alignment as a distinct challenge, while HiFi-KPI underscores the difficulty of structured extraction and reporting-period attribution (Wang et al., 2025; Aavang et al., 2026). The final comparison should focus on whether the observed error mechanisms are consistent with these themes, not on direct numerical ranking against incomparable benchmarks.

The use of an interpretable modular architecture also has implications for the architectural discussion. Its value should be judged by the accuracy, traceability and reproducibility actually demonstrated, not simply by being less computationally intensive than document AI alternatives. If rules struggle with previously unseen layouts or synonyms, this would provide a concrete basis for considering a learned component in future work.

## 7.3 Threats to validity

Internal validity may be affected by errors in gold-standard annotation, inconsistent normalisation, information leakage or tuning decisions influenced by the test set. The planned independent annotation check, company-separated split, frozen labels and strict source-access rules reduce these risks but cannot eliminate them. The final report should describe any departures from the protocol and whether they might favour one system.

External validity is constrained by the eligibility criteria, sample size, reporting-year coverage and limited set of financial metrics. Electronically filed iXBRL/HTML accounts are not representative of every Companies House filing. If the annotated sample contains few unusual layouts or difficult narrative disclosures, the observed performance may overstate generalisability. The report should quantify exclusions and describe the sampled population rather than implying broader coverage.

Construct validity depends on whether the evaluation definition captures the intended concept of reliable extraction. Complete-record F1 is appropriately strict, but it does not measure all aspects of downstream usefulness, such as whether the selected source evidence is the most appropriate accounting statement. Provenance checks and field-level diagnostics therefore remain important. Statistical validity depends on the number of independent documents and the uncertainty around paired differences; confidence intervals should be interpreted with appropriate caution.

## 7.4 Practical implications and research contribution

A reliable, traceable extractor could support the preparation of structured financial datasets and reduce some manual identification tasks. However, the project does not directly measure time savings, analyst productivity or suitability for production financial decisions. Such benefits must therefore remain potential implications rather than demonstrated outcomes. The contribution of the dissertation is more narrowly defined: an auditable dataset and extraction process, a controlled comparison of evidence sources, and an explanation of the observed strengths and failure modes.

\[COMPLETE AFTER TESTING: State the specific practical implications supported by the results, including any conditions under which manual verification remains essential.\]

# 8. Conclusion and Future Work

## 8.1 Research summary

This dissertation investigated whether combining visible financial statement tables and narrative disclosures improves the extraction of four financial metrics from UK Companies House annual accounts. The approach separated table and narrative extraction before applying interpretable, rule-based fusion, and evaluated complete metric–value–unit–period records rather than isolated numerical mentions, reflecting the need for accounting meaning and reporting context to be preserved.

## 8.2 Answers to research questions

\[COMPLETE AFTER TESTING: Answer RQ1 using the paired complete-record performance comparison and uncertainty analysis. Answer RQ2 using per-metric and ablation findings, distinguishing contextual clarification, duplicate evidence and explicit narrative values. Answer RQ3 using the error taxonomy and representative cases. Do not imply that fusion improves accuracy unless the observed evidence supports this.\]

## 8.3 Contributions and limitations

The intended contributions are a verified record schema and evaluation set, a reproducible modular extraction pipeline, and a controlled assessment of the value of combining evidence sources. The eventual conclusions will be bounded by the final dataset, metric coverage, eligibility criteria and observed implementation limitations. \[COMPLETE AFTER TESTING: Replace intended contributions with deliverables actually completed and specify the main limitation.\]

## 8.4 Future work

Future work could examine a larger and more varied corpus, additional accounting concepts, layout-aware extraction for non-HTML documents and more flexible learned candidate ranking. The priority of these extensions should follow the observed error patterns rather than an assumption that a more complex architecture is necessarily preferable.

# References

Aavang, R.T., Rizzi, G., Tjalk-Bøggild, R., Iolov, A., Zhang, M. and Bjerva, J. (2026) ‘HiFi-KPI: A Dataset for Hierarchical KPI Extraction from Earnings Filings’, in Proceedings of the Fifteenth Language Resources and Evaluation Conference, pp. 441–455. Available at: https://doi.org/10.63317/2nbsp7zzfb3g.

Amirul, S.M., Jaafar, N.I. and Azmi, A.A.C. (2022) ‘Two decades of XBRL: a science mapping of research trends and future research agenda’, Quality & Quantity, 56, pp. 2301–2324. Available at: https://doi.org/10.1007/s11135-021-01225-4.

Balsiger, D., Dimmler, H.-R., Egger-Horstmann, S. and Hanne, T. (2024) ‘Assessing large language models used for extracting table information from annual financial reports’, Computers, 13, 257. Available at: https://doi.org/10.3390/computers13100257.

Chen, Z., Chen, W., Smiley, C., Shah, S., Borova, I., Langdon, D., Moussa, R., Beane, M., Huang, T.-H., Routledge, B. and Wang, W.Y. (2021) ‘FinQA: a dataset of numerical reasoning over financial data’, in Proceedings of the 2021 Conference on Empirical Methods in Natural Language Processing. Online and Punta Cana, Dominican Republic: Association for Computational Linguistics, pp. 3697–3711. Available at: https://aclanthology.org/2021.emnlp-main.300/.

Companies House (n.d.) Free Accounts Data Product. Available at: https://download.companieshouse.gov.uk/en_accountsdata.html.

El-Haj, M., Rayson, P., Young, S. and Walker, M. (2014) ‘Detecting document structure in a very large corpus of UK financial reports’, in Proceedings of the Ninth International Conference on Language Resources and Evaluation (LREC’14). Reykjavik, Iceland, pp. 1335–1338. Available at: https://aclanthology.org/L14-1348/.

Huang, Y., Lv, T., Cui, L., Lu, Y. and Wei, F. (2022) ‘LayoutLMv3: Pre-training for Document AI with Unified Text and Image Masking’, in Proceedings of the 30th ACM International Conference on Multimedia (MM ’22), pp. 4083–4091. Association for Computing Machinery, New York, NY, USA. Available at: https://doi.org/10.1145/3503161.3548112.

Hoitash, R., Hoitash, U. and Morris, L. (2021) ‘eXtensible Business Reporting Language (XBRL): a review and implications for future research’, Auditing: A Journal of Practice & Theory, 40(2), pp. 107–132. Available at: https://doi.org/10.2308/AJPT-2019-517.

Müller-Wickop, N., Schultz, M. and Nüttgens, M. (2013) ‘XBRL: impacts, issues and future research directions’, in Rabhi, F.A. and Gomber, P. (eds.) Enterprise Applications and Services in the Finance Industry. Berlin, Heidelberg: Springer, pp. 112–130. Available at: https://doi.org/10.1007/978-3-642- 36219-4_7.

Perdana, A., Robb, A. and Rohde, F. (2015) ‘An integrative review and synthesis of XBRL research in academic journals’, Journal of Information Systems, 29(1), pp. 115–153. Available at: https://doi.org/10.2308/isys-50884.

Wang, Y., Ren, Y., Qian, L., Peng, X., Wang, K., Han, Y., Feng, D., Liu, X.-Y., Huang, J. and Xie, Q. (2025) ‘FinTagging: an LLM-ready benchmark for extracting and structuring financial information’, arXiv preprint arXiv:2505.20650. Available at: https://arxiv.org/abs/2505.20650.

Xu, Y., Li, M., Cui, L., Huang, S., Wei, F. and Zhou, M. (2020) ‘LayoutLM: pre-training of text and layout for document image understanding’, in Proceedings of the 26th ACM SIGKDD International Conference on Knowledge Discovery & Data Mining. New York: ACM, pp. 1192–1200. Available at: https://dl.acm.org/doi/10.1145/3394486.3403172.

Zhang, Y. and Zhang, H. (2023) ‘FinBERT–MRC: Financial Named Entity Recognition Using BERT under the Machine Reading Comprehension Paradigm’, Neural Processing Letters, 55(6), pp. 7393–7413. Available at: https://doi.org/10.1007/s11063-023-11266-5.

Zhu, F., Lei, W., Huang, Y., Wang, C., Zhang, S., Lv, J., Feng, F. and Chua, T.-S. (2021) ‘TAT-QA: a question answering benchmark on a hybrid of tabular and textual content in finance’, in Proceedings of the 59th Annual Meeting of the Association for Computational Linguistics and the 11th International Joint Conference on Natural Language Processing (Volume 1: Long Papers). Online: Association for Computational Linguistics, pp. 3277–3287. Available at: https://aclanthology.org/2021.acl-long.254/.

# Appendix A: Instructions for using the software/inspecting the code

Repository: [INSERT REPOSITORY LINK]

Requirements: Python 3.14 and Beautiful Soup 4 (`pip install beautifulsoup4`). Commands are run from the repository root.

1. Audit the discovery corpus: `python3 src/preprocessing/discovery_audit.py` writes `results/feasibility/discovery_audit.csv` and `discovery_audit_summary.md`.
2. Mark the gold-standard sample: `python3 src/annotation/mark_gold_standard.py` writes `results/feasibility/discovery_audit_gold_marked.csv` and `gold_standard_profile.md`.
3. Run the three systems: `python3 src/evaluation/run_systems.py --split test --version v1` writes predictions, abstentions and a run manifest to `results/evaluation/test/v1/`.
4. Score: `python3 src/evaluation/score.py --split test --version v1 --bootstrap 10000` writes `scores.json`, `results_summary.md`, `per_metric.csv`, `false_negatives.csv` and `false_positives.csv`.
5. Run the unit tests: `python3 -m unittest discover -s tests`.

The frozen v1 extractor and SHA-256 checksums of the extraction and scoring code are in `results/evaluation/frozen/`. The development log is `observations/log.txt`.

# Appendix B: AI tools and prompts used

Perplexity Computer, an AI assistant, was used during this project. [COMPLETE: list the prompts used, with dates, and describe which parts of the code and report the assistant contributed to, including the discovery audit and gold-marking scripts, the evaluation runner and scorer, the v1 extractor, and drafting of Chapters 4–6.]

# Appendix C: Development-set results

| System     | Predicted | TP  | Precision | Recall | Micro-F1 (95% CI)   | Macro-F1 |
|------------|-----------|-----|-----------|--------|---------------------|----------|
| Table-only | 187       | 177 | 0.947     | 0.797  | 0.866 (0.792–0.930) | 0.863    |
| Text-only  | 40        | 33  | 0.825     | 0.149  | 0.252 (0.168–0.340) | 0.271    |
| Fusion     | 192       | 180 | 0.938     | 0.811  | 0.870 (0.801–0.930) | 0.865    |

Development set: 40 filings, 222 gold records; 2,000 document-level bootstrap resamples. These results were used for rule development and are not an unbiased estimate of performance.
