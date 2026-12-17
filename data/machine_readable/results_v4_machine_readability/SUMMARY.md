# Machine readability of the AI-use record, all chapter papers

Papers counted: 92 (Claude (Sonnet pass, Opus review) 47, gpt-6.1-terra (pass and review) 45).
Built by `chapter1/machine_readable/results.py` from the settled review answers and the human-check answers (`human_check/answers.csv`, which override the readers for the parts checked); every count is in `mr_tables.json` and every paper in `mr_papers.csv`.

The question: for each part of the study's own AI-use record (the prompts, outputs, code and settings the study actually used or got), can software read its fullest version as text? A part counts when the paper gives at least an excerpt of the study's own; a part given only as an illustrative example is counted apart, and a part described in words alone has nothing to read. Mechanisms: M1 inside an image; M2 text that does not extract intact; M3 only in a non-text form (video, app, binary file); M4 not retrievable.

## Per part: the form of the fullest version of the study's own part

| Part | With the study's own content | Text | M1 | M2 | M3 | M4 | Blocked | Example only (blocked) |
|---|---|---|---|---|---|---|---|---|
| prompt | 60 of 92 (65%) | 48 | 11 | 1 | 0 | 0 | 12 of 60 (20%) | 12 (6) |
| output | 56 of 92 (61%) | 42 | 12 | 2 | 0 | 0 | 14 of 56 (25%) | 11 (7) |
| code | 28 of 92 (30%) | 26 | 1 | 1 | 0 | 0 | 2 of 28 (7%) | 0 (0) |
| settings | 84 of 92 (91%) | 82 | 2 | 0 | 0 | 0 | 2 of 84 (2%) | 0 (0) |

## Paper-level measures

- Papers giving at least an excerpt of the study's own record in some part: 88 of 92 (96%).
- **Narrow** (a part of the study's own record whose fullest version is inside an image or does not extract intact, M1 or M2): 21 of 92 (23%).
- **Broad** (a part of the study's own record blocked by any mechanism, M1 to M4): 21 of 92 (23%).
- Papers with an own part blocked, by mechanism: M1 18 of 92 (20%); M2 4 of 92 (4%); M3 0 of 92 (0%); M4 0 of 92 (0%).
- Secondary, examples: papers whose only blocked parts are illustrative examples 9 of 92 (10%); narrow including examples 30 of 92 (33%), broad including examples 30 of 92 (33%).
- Secondary, every place a part appears (a paper counts when some appearance is blocked, even if the same part is also given as text elsewhere; examples included): narrow 62 of 92 (67%), broad 64 of 92 (70%).

## By pipeline (papers were assigned by a seeded draw)

| Pipeline | Papers | Narrow | Broad | Narrow including examples |
|---|---|---|---|---|
| Claude (Sonnet pass, Opus review) | 47 | 12 of 47 (26%) | 12 of 47 (26%) | 18 of 47 (38%) |
| gpt-6.1-terra (pass and review) | 45 | 9 of 45 (20%) | 9 of 45 (20%) | 12 of 45 (27%) |
| Two-sided Fisher exact p | | 0.622 | 0.622 | 0.271 |

## Human check

- Parts checked: 12, in 8 sampled papers.
- Confirmed as only a picture or broken text: 12 of 12; a text copy elsewhere: 0.
- What the parts show: the study's own 5, an illustrative example 6, not AI material 1.
- The reader's own-or-example call agreed with the check on 8 of 12 parts. Disagreements: B2-041 output (reader own, check not_ai); B2-041 prompt (reader own, check example); B2-042 output (reader example, check own); PW06 output (reader example, check own).
- Sampled papers on the narrow measure with the readers' calls: 4 of 8; after the check: 3 (B2-042 B2-063 PW06).

## Checks

- Claude (Sonnet pass, Opus review): 47 readings; 0 evidence quotes not verbatim; 1 packets not read in full.
- gpt-6.1-terra (pass and review): 45 readings; 2 evidence quotes not verbatim; 0 packets not read in full.
- Check papers read by both pipelines, parts whose form agrees: B2-058 4 of 4; B2-061 4 of 4; PW13 4 of 4.

The completeness verdicts and every other count, kept for reference and not used by the chapter: `results_v4_full_with_completeness/`.

