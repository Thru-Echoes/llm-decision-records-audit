# Eight further questions per policy text

Each of the 288 archived policy texts in the library (`../versions/`) was read again for eight questions that the topic coding (`../policy_codes/`) does not ask. The answers are joined to the 93 audited papers at each paper's published date. Nothing here changes the earlier codes, the scores, or the chapter variables.

The counts were coded by two model coders and then checked by people. `HEADLINE_HUMAN_CHECK.md` records what was checked and by whom.

The headline (0 of 288 texts ask which decisions came from AI) is human-checked: the investigator read the 79 passages behind it and found that none asks about decisions, and confirmed every passage of which_outputs, fate_of_outputs and human_role against its own question (2026-11-17, `HEADLINE_HUMAN_CHECK.md`, `human_review.csv`). Those three questions are human-checked; the other five are still AI-coded.

## The questions

The full definitions given to the coders are in `../../../agent/v3/EXTRA_QUESTIONS.md`.

| Key | Question | Maps to |
|---|---|---|
| which_outputs | Does the text ask which specific outputs, results, content, analytical steps or decisions came from AI? Graded "specific outputs or decisions", "parts or sections only", or "no". | rubric D1 |
| fate_of_outputs | Does it ask what became of the AI's outputs (accepted, changed, rejected, how edited or incorporated)? | rubric D2 |
| human_role | Does it ask authors to describe the human role (who directed, supervised or reviewed the AI, the extent of oversight)? | D, F |
| records | Does it ask authors to supply, keep or make available prompts, outputs, logs, settings? Where and which are recorded. | G1, G2 |
| limitations | Does it ask authors to discuss limitations, bias or errors of the AI use, or its effect on the results? | E |
| consequence | Does it name an action the venue will or may take when the AI rules are broken (reject, retract, correct, investigate, sanction)? | enforcement |
| venue_checks | Does it say the venue will or may check for AI use, or ask for evidence of it? | enforcement |
| guidance | Does it name an outside body or guideline (COPE, ICMJE, WAME, STM) as a basis or resource for its rules? | context |

A quote of either coder is marked "instruction" or "example" (sample disclosure wording, template). Only instructions make an answer yes. Examples are kept in `example_quotes`.

## How the answers were made

1. **Sentence pool, no model** (`scripts/extra_questions.py pool`). The 288 texts were split into sentences: 8,069 unique sentences. 5,134 of them lie within two sentences of an AI mention, and a keyword screen per question kept 1,039 of those for reading. The results are in `sentence_pool.jsonl` and `claude/chunks/`.
2. **Coder 1, the session model (claude-opus-5-5)** read the 1,039 screened sentences, each shown once with the sentence before and after it, and labelled every sentence that answers a question. It also labelled 14 sentences that the screen had missed but that appeared as context. The screen therefore misses some passages, and gpt's full reading is the recall net. The 167 labels on 156 sentences are in `claude/labels.jsonl`, written by `claude/add_labels.py`. A label carries to every version that contains the sentence.
3. **Coder 2, gpt-6.1-sol** read every one of the 288 texts in full, blind to coder 1, through `scripts/extra_questions.py gpt`. Its forms are validated: every quote must be verbatim in the text, every yes needs an instruction quote, and every no needs none.
   - All 288 forms were accepted, 286 on the first attempt.
   - Token use was 1.03 M input (0.66 M cached) and 0.18 M output, about $4 at the rates implied by the earlier library run.
   - Calls are logged in `../calls.jsonl` as task `extra-gpt`, and the run log is `gpt_run.log`.
4. **Disputes.** Where the two coders give a different answer for a version, the passages of the side that says more are disputed.
   - There were 75 distinct disputed passages. `adjudication.jsonl` decides each one (accept, reject, or "parts or sections only") with a reason.
   - The adjudication is AI-made, by the same model as coder 1, so it is not independent. That is why every disputed passage goes to the human pass.
   - A passage rejected in adjudication is also dropped where both coders happened to agree.
5. **Third check on the decision question, no model.** Every sentence in all 288 texts that has a decision word (decision, choice, judgment, interpretation) within one sentence of an AI mention was listed: 125 sentences in 96 versions. Each was read once, and the reading is recorded in `decision_word_readings.csv`.
6. **Join, no model** (`scripts/extra_questions.py merge`, which runs `scripts/extra_merge.py`). Answers go to papers through the primary pages in force at the published date, the chapter's reading. The join also computes the typed pages-disagree measures from the adjudicated clauses and the two recall checks of the earlier coding.
7. **Beside the human rubric scores, no model** (`scripts/extra_rubric_join.py`, run by the same `merge` command). For each question that maps onto a rubric variable, the papers whose venue asked are compared with the papers whose venue had policy text but did not ask: which_outputs with D1, fate_of_outputs with D2, human_role with B2, records with G1 and G2, limitations with E2. The enforcement questions are given with the mean D score and the compliance category on each side. The scores are the final human sheet the chapter uses, and the whole-sample counts reproduce the chapter's (D1 full 14 of 92, D2 absent 48 of 90). Output: `out/RUBRIC_JOIN.md` and `out/rubric_join.csv`.

## Results (all in `out/`, generated, never edited by hand)

`out/SUMMARY.md` has every count with its total and percentage. The main ones, over the 86 chapter papers with policy text at the published date:

- **Which decisions came from AI: no policy asks.**
  - The coders found 0 of 288 texts that ask at the specific grain and name decisions, choices, judgment or interpretation.
  - The decision-word screen confirms it: of 125 sentences, 0 ask authors to identify which decisions came from AI. 46 are rules about editors' own decisions, 10 say interpretation must be the authors' own, 9 say which uses must be disclosed, 4 are example wording, and 56 are commentary.
  - The closest texts are:
    - PLOS: "which aspects of the study, article contents, data, or supporting files were affected/generated by AI tool usage".
    - Wiley's 2025 guidance:
      - It requires "the author's role in directing or reviewing the work of the AI Technology".
      - It says the methodology "must demonstrate that you … made final decisions about content".
      - Its sample statements say that the authors "confirmed the final inclusion and exclusion decisions".
- **Specific outputs.** 28 of 86 papers (33%) faced a rule at the specific grain. Most are image or figure rules (captions, labels). Beyond image rules, 4 of 86 did: PLOS ONE, two in Environmental Science & Technology, and CHI 2024. 19 more faced a rule that asks only for sections.
- **What became of outputs:** 9 of 86 (10%), all ACM ("any post-generation editing"). 3 of the 59 papers that met everything asked.
- **Human role:** 5 of 86 (6%), Elsevier ("the extent of their oversight") and one Wiley venue.
- **Records:** 26 of 86 (30%). Elsevier, ACM, ACS, IOP, Frontiers and Wiley ask for prompts, outputs or other records in the paper or supplement, or kept by authors.
- **Limitations:** 1 of 86. Sage and the evidence-synthesis guidance of Environmental Evidence ask, but few chapter papers faced those pages.
- **Consequence named:** 15 of 86 (17%). The earlier marker said yes for 66 versions. The new answer, which needs a named action linked to the AI rules, says yes for 48 of those and for no other version.
- **Venue checks:** 45 of 86 (52%).
- **Outside guidance stated as a basis:** 40 of 86 (47%), mostly COPE.
- **Pages that disagree,** computed from the clauses and needing no model:
  - The venue had more than one primary page with AI clauses for 78 of 86 papers.
  - Two pages give the same item a different strength for 40 of 86. The earlier V5_pages_disagree gave 46, because it also counted pages whose only clauses were unclassified.
  - Pages name places with nothing in common for 7 of 86.
  - An item is asked on one page and not on another for 38 of 86.
  - The evidence, with quotes, is in `out/pages_disagree_evidence.csv`.

- **Under the rules closest to the decision items, the papers mostly did not record the decisions either** (`out/RUBRIC_JOIN.md`, counts only). These rules ask authors to identify generated content or the aspects affected, not analytical decisions, and the ACM rule applies only when entire sections were generated, so this is not a compliance reading.
  - Of the 8 papers under ACM's rule, which asks for "any post-generation editing (such as rephrasing the generated text)", 7 report nothing on what became of the AI-involved decisions (D2 = 0), against 38 of 76 (50%) of the other papers with policy text.
  - Of the 4 papers under a rule asking for specific outputs beyond image rules (PLOS ONE: "which aspects of the study, article contents, data, or supporting files were affected/generated"; ES&T: "identification of prompts and the resulting generated content"; CHI 2024, ACM), none fully documents which decisions came from model outputs (D1: 3 partly, 1 not at all), against 13 of 82 (16%) fully elsewhere.
  - Where the venue asked for records (25 papers), prompts are fully shared in 10 (40%), against 18 of 60 (30%) elsewhere; outputs in 3 (12%), against 11 of 60 (18%).
  - Mean D is 0.32 where a consequence is named and 0.34 where not; 0.36 where the venue says it checks and 0.31 where not.

Agreement of the two coders over the 288 versions, before adjudication, ranges from 87.5% (which_outputs, mostly image-caption rules that coder 1 did not grade as specific) to 98.6% (`out/agreement.csv`).

## Checks of the earlier coding, found in the same pass

- `out/quote_check_existing.csv`: all 3,689 clause quotes of the earlier final codes are verbatim in their texts.
- `out/coverage_unmatched.csv`: 437 author-facing AI sentences with directive wording (must, should, disclose ...) in 147 versions that no earlier clause quote contains.
  - Most are restatements or headings, but this is the list to scan for missed instructions in the human pass.
  - Sentences for reviewers and editors are left out.
- `out/consequence_three_way.csv`: the earlier consequence marker beside both new coders.

## The human pass

`out/for_human_pass.csv` has 328 rows, one per distinct passage and question:

- 291 passages behind a final yes.
- 37 disputed passages that the AI adjudication rejected or downgraded.

To record decisions:

1. Copy `out/for_human_pass.csv` to `human_review.csv` in this folder. `out/` is regenerated, so the copy must live outside it.
2. Fill `reviewer_decision` with `accept`, `reject` or `parts or sections only`, and `reviewer_note` if useful. Blank means no change.
3. Run `python3 extra_questions.py merge` from `scripts/`, then `python3 -m pytest -q tests` from `venue_policies/`.

Reviewer decisions override both coders and the AI adjudication. Versions they touch get the status "human-reviewed". No model call is needed.

## Rerunning

- Merge only, after any edit to labels, adjudication or the human review: `python3 extra_questions.py merge`. It takes about 10 s and makes no model calls.
- gpt coder: `python3 extra_questions.py gpt` codes only versions without an accepted form in `gpt/`. Delete a file to recode that version.
- New versions after a library refresh: run `pool`, read the new screened sentences (`claude/chunks/`), add labels with `claude/add_labels.py`, then run `gpt` and `merge`.

## Files

| Path | What |
|---|---|
| sentence_pool.jsonl | unique sentences with versions, AI nearness, screen hits, context |
| claude/chunks/, claude/labels.jsonl, claude/add_labels.py | coder 1 input, labels, label writer |
| gpt/<version_id>.json | coder 2 CallResult per version |
| adjudication.jsonl | AI decision per disputed passage, with reason |
| decision_word_readings.csv | reading of each decision-word sentence |
| human_review.csv | (created by the reviewer) human decisions |
| out/ | generated tables listed above, including RUBRIC_JOIN.md and rubric_join.csv |

Tests: `tests/test_extra_questions.py`. It revalidates every gpt form against its text, checks that every label is verbatim in every version it reaches, rebuilds the merge, checks that no dispute is undecided and that every final quote is in its version, checks the reviewer override, and rebuilds the join with the human rubric scores and checks it against the chapter's audit counts.
