# Machine readability of the papers' AI-use records

The chapter's measure (section 2.3.4) asks, for each part of a study's own AI-use record (the prompts, outputs, code,
and settings the study used or got), whether software can read its fullest version as text. Its result is in
`results_v4_machine_readability/`: 21 of the 92 papers (23%) gave some part of their own record only as an image or as
text that does not extract intact. `SUMMARY.md` there gives every count and `mr_papers.csv` every paper.

| Path | Contents |
|---|---|
| `results_v4_machine_readability/` | The chapter's results: the form of each part, per paper and in total |
| `results_v4_full_with_completeness/` | Further counts from the same readings, kept for reference: how complete each part is, and every appearance of a part rather than its fullest version. The chapter does not use them |
| `full_v4_2026-11-15/`, `sample_v4_2026-11-15/` | The readings of each paper by the two model pipelines, with their reviews and run records |
| `human_check/` | The investigator's check of a seeded sample of parts, with its answers, which override the model readings for the parts checked |
| `supplements_inventory.csv`, `SUPPLEMENTS.md`, `supplement_status.json` | The supplementary material of each paper and its retrieval status |
| `batches.json`, `full_v4_plan.json` | The seeded assignment of papers to the two pipelines |
| `link_corrections.json` | Hand-recorded corrections of links that the PDF text garbles, each with its reason |

The readings were made by language models from a packet of each paper's text, images, supplements, and linked
repositories. The authors verified the answers against the papers and their files (Chapter 1, section 2.3.4), and
`human_check/` holds the recorded check of a seeded sample of parts. The packets are built from the papers' own files,
which are publisher content and are not shared.
