# Where each reported number comes from

Every number in the chapter comes from a module in this package, rebuilt from the saved inputs in `inputs/` by one
command, with a test on the real data. Nothing is typed in by hand. The table maps each section of the chapter to the
module that computes its numbers and the file that holds them.

| Chapter section | Numbers | Module (`python -m ...`) | Output |
|---|---|---|---|
| 2.3.1, S1, S2, Figure S1 | Records at each step of the search and screen, the sample of 100, the 92 papers, the check of the AI-assisted screen | `chapter1.sampling_flow.counts`, `chapter1.sampling_flow.screening_check` | `data/sampling_flow/`, rows `screen_check_*` of `data/numbers/NUMBERS.md` |
| 2.2, 3.1, Figure 4, Appendix A | Survey counts and percentages (53 complete responses, 44 AI users) | `chapter1.survey.figure_counts`, `chapter1.survey.answer_counts` | `data/survey/` |
| 3.2.1 to 3.2.9, Figure 5, Tables S6 to S8 | Rubric scores: dimension means, variable shares, D by paper type, intervals at both bounds | `chapter1.numbers.rubric`, `chapter1.figures.rubric` | `data/numbers/NUMBERS.md`, `rubric_numbers.csv`, `data/figures/` |
| 3.2.2 | The combined per-paper table behind the subset results | `chapter1.explore.dataset` | `data/explore/chapter_papers_combined.csv`, `DATA_DICTIONARY.md` |
| 2.3.3, S5, Tables S4 and S5 | Agreement among the human coders, the combining rule, the 47 cells settled by discussion | `chapter1.supplement.scoring` | `data/supplement/` |
| 2.3.4, 3.2.9 | Machine readability of each paper's AI-use record | `chapter1.machine_readable.results` | `data/machine_readable/results_v4_machine_readability/` |
| 2.4, 3.3, Tables 2 and 3, S6 | Journal AI-use policies in force on each paper's dates, and what they asked beside what the papers documented | `inputs/lit_review/venue_policies/scripts/` (`score.py`, `build_chapter_variables.py`, `extra_questions.py merge`, `submission_only.py`) | `inputs/lit_review/venue_policies/data/library/out/chapter/`, `.../extra_questions/out/` |

## Checking a text against the outputs

`python -m chapter1.checks.draft_numbers <text.md>` flags any count, decimal, or percentage in the Methods and Results
that does not trace to a current output file. Zero flags means every such number matches a current output. It does not check that a number is used with the right meaning.

## What is not shared

- The papers' own files (publisher PDFs, supplements, page images and the reading bundles built from them). The
  modules that read them (`chapter1.machine_readable.bundle`, `packet`, `refresh`, `supplements`) run only where those
  files exist, and their tests are skipped otherwise. The settled readings and every result built from them are here.
- The raw survey answers. The counts built from them are in `data/survey/`, and the modules that need the raw answers
  skip their tests without them.
- Abstracts and keywords from the database exports, which are licensed text. Titles, authors, and DOIs are kept.
- The identities of the human coders. Three people scored the papers. They appear as four columns, coder_1 to coder_4,
  because coder_1 and coder_2 are one coder's scores from two rounds on different papers.
