# Machine readability of the AI-use record, all chapter papers, version 4

Papers counted: 92 (Claude (Sonnet pass, Opus review) 47, gpt-6.1-terra (pass and review) 45).
Built by `chapter1/machine_readable/results.py` from the settled review answers; every count is in `tables.json` and every paper in `papers.csv`.

## Completeness per part (the review's overall verdict)

| Part | none | description only | example only | partial | likely complete | Given, liberal | Given, conservative |
|---|---|---|---|---|---|---|---|
| prompt | 3 | 17 | 11 | 52 | 9 | 72 of 92 (78%) | 9 of 92 (10%) |
| output | 0 | 24 | 13 | 50 | 5 | 68 of 92 (74%) | 5 of 92 (5%) |
| code | 45 | 19 | 0 | 21 | 7 | 28 of 92 (30%) | 7 of 92 (8%) |
| settings | 1 | 7 | 0 | 82 | 2 | 84 of 92 (91%) | 2 of 92 (2%) |

Liberal: example only, partial or likely complete. Conservative: likely complete only. A complete part can never be proven from the paper, so likely complete is the reader's reasoned judgement.

## Form of the given parts, liberal reading

| Part | Given | text | image | text not extractable | video or app | not retrievable | Not machine readable |
|---|---|---|---|---|---|---|---|
| prompt | 72 | 54 | 17 | 1 | 0 | 0 | 18 of 72 (25%) |
| output | 68 | 46 | 20 | 2 | 0 | 0 | 22 of 68 (32%) |
| code | 28 | 26 | 1 | 1 | 0 | 0 | 2 of 28 (7%) |
| settings | 84 | 82 | 2 | 0 | 0 | 0 | 2 of 84 (2%) |

Papers giving at least one part: 90 of 92 (98%). Papers with at least one given part only in a form software cannot read: 30 of 92 (33%).

## Form of the given parts, conservative reading

| Part | Given | text | image | text not extractable | video or app | not retrievable | Not machine readable |
|---|---|---|---|---|---|---|---|
| prompt | 9 | 7 | 2 | 0 | 0 | 0 | 2 of 9 (22%) |
| output | 5 | 3 | 0 | 2 | 0 | 0 | 2 of 5 (40%) |
| code | 7 | 7 | 0 | 0 | 0 | 0 | 0 of 7 (0%) |
| settings | 2 | 2 | 0 | 0 | 0 | 0 | 0 of 2 (0%) |

Papers giving at least one part: 15 of 92 (16%). Papers with at least one given part only in a form software cannot read: 4 of 92 (4%).

## Paper-level measures

- Narrow (some own-material item only in a picture or in text that does not extract): 62 of 92 (67%).
- Broad (some own-material item in a picture, text that does not extract, a video or app, or a link that cannot be retrieved): 64 of 92 (70%).

## Repository text cut at the packet cap

- Packets with at least one repository's text cut: 30 of 92 (33%).
- One of the paper's own repositories cut: 22 of 92 (24%) (B2-001 B2-006 B2-027 B2-029 B2-033 B2-035 B2-041 B2-042 B2-043 B2-044 B2-054 B2-060 B2-068 P004 P007 P013 P024 P026 P036 P041 PW02 PW06).
- Only cited repositories cut: 8 of 92 (9%) (B2-005 B2-011 P001 P018 P020 P029 P035 PW08).

## By pipeline (papers were assigned to pipelines by a seeded draw, not by hand)

| Pipeline | Papers | prompt given, liberal | output given, liberal | code given, liberal | settings given, liberal |
|---|---|---|---|---|---|
| Claude (Sonnet pass, Opus review) | 47 | 38 of 47 (81%) | 38 of 47 (81%) | 18 of 47 (38%) | 39 of 47 (83%) |
| gpt-6.1-terra (pass and review) | 45 | 34 of 45 (76%) | 30 of 45 (67%) | 10 of 45 (22%) | 45 of 45 (100%) |
| Two-sided Fisher exact p | | 0.617 | 0.156 | 0.115 | 0.006 |

Papers went to a pipeline by a seeded draw, so a small p-value points to a difference in how the two pipelines judge a part, not in the papers they read.

## Checks of the settled readings

| Pipeline | Readings | Quotes not verbatim | Papers with such a quote | Packet not fully read | Pictures not listed as viewed |
|---|---|---|---|---|---|
| Claude (Sonnet pass, Opus review) | 47 | 0 | 0 | 1 | 0 |
| gpt-6.1-terra (pass and review) | 45 | 2 | 2 | 0 | 564 |

The API model receives every picture in its request but does not list them, so its count of pictures not listed is a reporting gap, not unread pictures.

## Cross-check: the check papers read by both pipelines

| Paper | Part verdicts agreeing | Part forms agreeing | Claude | gpt-6.1-terra |
|---|---|---|---|---|
| B2-058 | 3 of 4 | 4 of 4 | prompt partial/text; output partial/text; code none/not_given; settings partial/text | prompt partial/text; output partial/text; code description_only/not_given; settings partial/text |
| B2-061 | 4 of 4 | 4 of 4 | prompt partial/text; output description_only/not_given; code none/not_given; settings partial/text | prompt partial/text; output description_only/not_given; code none/not_given; settings partial/text |
| PW13 | 4 of 4 | 4 of 4 | prompt partial/image; output description_only/not_given; code partial/image; settings partial/image | prompt partial/image; output description_only/not_given; code partial/image; settings partial/image |

Counted reading per check paper (seeded draw): B2-058 gpt-6.1-terra (pass and review), B2-061 Claude (Sonnet pass, Opus review), PW13 Claude (Sonnet pass, Opus review).

