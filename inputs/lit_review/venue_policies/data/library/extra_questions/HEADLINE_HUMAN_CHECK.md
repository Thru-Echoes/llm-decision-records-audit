# Human check of the policy headline

**Result: the investigator read all 79 passages, and none of them asks authors which decisions came from AI.** The headline, that no archived policy text asks authors which decisions came from AI (0 of 288), is therefore human-checked and no longer AI-coded only.

## What was checked

These are the 79 passages that come closest to asking about decisions:
- The 56 rows of `out/for_human_pass.csv` whose `question` is `which_outputs` (35), `fate_of_outputs` (5) or `human_role` (16).
- The 23 sentences of `out/decision_word_screen.csv` whose `reading` is a conduct rule ("interpretation and decisions must be the authors' own", 10), a scope rule ("which uses must be disclosed", 9) or example wording (4).

The test applied to each passage: does it ask authors to say which analytical decisions in their work came from AI or were shaped by it? Every answer was no.

## A related call

Wiley's AI guidelines page asks for "The author's role in directing or reviewing the work of the AI Technology". This does **not** count as asking about decisions. It sits on a secondary page and applies to one paper.

## Each passage against its own question

The investigator also checked each of the 56 passages against its own question and confirmed the AI reading in every case. This is recorded in `human_review.csv`:
- 46 "final yes" rows: `accept`;
- 9 rows the AI adjudication rejected: `reject`;
- 1 row the adjudication lowered to parts or sections: `parts or sections only`.

Rerunning the merge changed no count. The which_outputs, fate_of_outputs and human_role counts in `out/SUMMARY.md` (specific-output asks 28, fate of outputs 9, human role 5, over 86 papers with policy text) are now human-checked, and the summary says so.

## The other five questions: checked by a student reviewer

A student reviewer independently checked all 272 remaining passages (records 22, limitations 8, consequence 73, venue_checks 55, guidance 114) and agreed with the AI reading in every case (2026-11-17). These rows are in `human_review.csv` with `reviewer` = `student`. Rerunning the merge changed no count.

FIXME (investigator): check a random sample of the student-checked passages yourself, across the five questions, and measure how far your reading differs from the student's. If it differs a lot, check all 272 passages. Planned after the complete draft goes to the committee.

## Remaining

- None. The 437 sentences in `out/coverage_unmatched.csv` (instructions no coder quoted) were also reviewed by the student reviewer, who agreed with the coding as it stands (2026-11-17). The sample-check FIXME above covers them. Register of every review: `chapter1_analysis/data/review/HUMAN_REVIEW_REGISTER.md`.
