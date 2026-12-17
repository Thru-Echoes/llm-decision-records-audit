# Venue AI-policy library

Scores each of the 93 audited papers against the AI policy text its venue showed on the paper's received, accepted and published dates. The policy text always comes from dated archive captures (Wayback Machine, arquivo.pt), never from the live site or from memory. The outputs feed rubric variables G4a and G4b (coding_rubric.md) and the finer variables proposed in records/PROPOSAL_variables_2026-10-22.md.


Every policy text was coded by two model coders and a checker, and the investigator checked the coding of the
policies and papers and every hand correction (data/library/inline_overrides.json). Scoring is liberal: a disclosure in
some form counts even when it is not in the place or form the venue asked for. The chapter variables, defined in
CHAPTER_VARIABLES.md, are in data/library/out/chapter/ for the 92 papers of the chapter.

## Layout

| Path | Contents |
|---|---|
| scripts/ | pipeline code (see below) |
| tests/test_library.py | pytest suite for the pipeline (run from this folder: python3 -m pytest -q tests) |
| agent/v3/ | instructions given to the models: DISCOVERY.md, POLICY_CODER.md, PAPER_CODER.md, CHECKER.md |
| data/venues.json, data/paper_dates.json | venue list with policy setter and paper keys, and each paper's dates |
| data/library/seed_pages.csv | known page addresses merged into discovery |
| data/library/discovery/ | saved discovery forms, two per policy setter |
| data/library/pages.csv | page registry (page, setter, level, layer, applies_to, reason) |
| data/library/captures.json, selections.csv/.json | archive captures found per page, and the capture selected for each page and target date |
| data/library/versions/ | the AI-relevant excerpt of each distinct policy text, one file per version_id (a hash of its sentences) |
| data/library/policy_codes/, paper_codes/ | coder1, coder2, checker and final forms as returned by the model |
| data/library/extra_questions/ | eight further questions per policy text, both coders, adjudication, joined tables (its README.md) |
| data/library/inline_overrides.json | every hand correction (paper fields, wording grades, scope), applied only to the adjudicated source |
| data/library/verb_table.csv | ordered regular expressions that grade a rule's verb as 3 obligation, 2 expectation, 1 request, 0 none |
| data/library/implied_topics.csv | wording that leaves a tool-name requirement undefined (used by the name-plus-version reading) |
| data/library/out/<source>/ | scored outputs: paper_outcomes, policy_by_target, review_items, summary |
| data/library/out/report.json, agreement.csv | agreement, timing and cost report |
| data/library/calls.jsonl | one row per model call (task, item, accepted, attempts, seconds, tokens, batch) |
| data/library/batches/ | Batch API state per run, kept as <name>.done.json |
| agent/*.md (top level), scripts agent_harness.py, agent_schema.py, compare_runs.py, derive.py, get_agreement.py, run_passes.py | the earlier per-venue agent design, whose fetch and model-call helpers the library pipeline still uses |

## Pipeline

Run from scripts/. Setter lists are comma-separated policy_setter names from data/venues.json, and omitting them means all.

1. `python3 discover_pages.py "<setter>,..."` asks gpt-6.1-sol twice per setter for candidate pages and merges them with the seed pages into pages.csv. `--rebuild` rebuilds the registry rows from the saved forms and seeds without calling the model.
2. `python3 fetch_library.py [setters]` selects, for every page and target date (received, accepted, published, plus reference dates R2024, R2025, R2026), the latest readable capture on or before it, and writes captures, selections and versions. It reuses data/fetch_cache, so a rerun only fetches what is new.
3. `python3 code_items.py policy [setters] [--batch]` and `python3 code_items.py paper [setters] [--batch]` run two coders and then the checker on the slots where they differ. Items already accepted are skipped. `--batch` uses the OpenAI Batch API at half price, and an interrupted batch run resumes from data/library/batches/<name>.json.
4. `python3 score.py <source>` for each source in coder1, coder2, final and adjudicated. No model is involved. adjudicated is final plus inline_overrides.json.
5. `python3 report_library.py` writes the agreement and timing report.
6. `python3 build_chapter_variables.py` writes the chapter variables, their summary and their agreement table to data/library/out/chapter/ (CHAPTER_VARIABLES.md).

Model: gpt-6.1-sol (scripts/llm.py, MODEL). The OpenAI key is read from the OPENAI_API_KEY environment variable and never printed.

## Re-evaluating the results

Most changes need only steps 4 and 5, which take about a minute and cost nothing.

- A hand correction: add it to data/library/inline_overrides.json, then rerun `score.py adjudicated` and `report_library.py`. The file has three lists, and every entry carries a reason. `papers` replaces one coded field of one paper. `wording` sets the level and label of an operative phrase, for one version_id or "*", optionally only where the clause quote contains `quote_contains`. `scope` sets applies_to for clauses whose quote starts with `quote_prefix`.
- A different strength grading: edit verb_table.csv, then rerun step 4 for all sources. Tests in tests/test_library.py pin the expected grades of known phrases.
- A different reading: the readings are coded in scripts/score.py (see its docstring). Every reading is a column, so a new interpretation is a new column, not a replacement.
- A new or missed page: add it to seed_pages.csv, run `discover_pages.py "<setter>" --rebuild`, then steps 2 to 5 for that setter. Only new versions are coded.
- Comparing before and after: copy out/adjudicated/paper_outcomes.csv first, then diff the category columns.

## Not shared

The archived page captures (snapshots/, data/fetch_cache/) are full publisher pages and are not shared. The
AI-relevant excerpt of every policy version the coding used is in data/library/versions/, and captures.json gives the
archive address of each capture, so fetch_library.py can fetch them again. The paper texts the paper coders read are
publisher content and are not shared either. report_library.py reads those texts for the paper rows of out/report.json and out/agreement.csv, so
the committed files, built with them, keep rows that a rerun here would leave out. Every other output reruns from
what is here and reproduces the committed files.
