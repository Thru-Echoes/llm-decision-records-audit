# llm-decision-records-audit

Code, data, and decision log for *AI use is disclosed but its decisions are not: an audit of environmental science
papers and journal policies*, Chapter 1 of the PhD dissertation *What the Record Leaves Out: Decisions, Silences, and
Voices in AI-Assisted Environmental Science* (Oliver Muellerklein, University of California, Berkeley, 2026).

## The study

The study asks whether the published record of environmental science lets a reader tell which decisions in a study
were made by a large language model (LLM) and which by the researchers, what the researchers did with the model's
outputs, and how to replicate the work. It has three parts:

- **A survey** of environmental science researchers at UC Berkeley on how they use AI tools and what they record
  (53 complete responses).
- **An audit** of 92 environmental science papers, published from 2024 to 2026, that used a generative language model
  in the research. Human coders scored each paper on a rubric of 17 variables in seven questions, and each paper's AI
  materials were checked for machine readability.
- **The journal AI-use policies** in force on each paper's dates of receipt, acceptance, and publication, read from
  dated archive captures and compared with what each paper documented.

Every number, figure, and table of the chapter is computed by the code here, and none is typed in by hand. Most are
rebuilt from the inputs in this repository. The steps that need the papers' own files or the raw survey answers, which
are not shared, start from their saved outputs, which are included.

## Where to start

| File | What it gives you |
|---|---|
| `TRACEABILITY.md` | For each section of the chapter, the module and the output file behind its numbers |
| `data/numbers/NUMBERS.md` | Every rubric number of the chapter, with 95% intervals |
| `inputs/lit_review/venue_policies/data/library/out/chapter/SUMMARY.md` | The journal-policy results |
| `log/README.md` | The decision log of the study's workflow |

## Layout

| Path | Contents |
|---|---|
| `chapter1/` | The analysis package. Every module states its inputs, outputs, and side effects |
| `tests/` | One test file per module, run on the real data |
| `data/` | Outputs: the reported numbers, figures, supplement tables, survey counts, screening check, machine-readability readings and results, and the combined per-paper table (`data/explore/chapter_papers_combined.csv`, described in `DATA_DICTIONARY.md`) |
| `inputs/lit_review/scores/` | The human scores of the 92 papers, cell by cell, with the summary of how they were combined |
| `inputs/lit_review/papers/` | The search and screening records, the AI-assisted screening decisions, the human check of the screen, the sample draw, and the list of papers |
| `inputs/lit_review/venue_policies/` | The journal AI-use policy library, with its own code, tests, coding instructions, coded policy excerpts, and results (its `README.md` describes the pipeline) |
| `inputs/lit_review/author_metrics/` | Bibliometric fields of the audited papers |
| `log/` | The decision log, readable by people and by software |

## Reproducing the results

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). None of these commands calls a language model.

```
uv sync --extra dev
uv run python -m pytest                                   # all tests, on the real data
uv run python -m chapter1.numbers.rubric                  # data/numbers/
uv run python -m chapter1.figures.rubric                  # data/figures/
uv run python -m chapter1.supplement.scoring              # data/supplement/
uv run python -m chapter1.sampling_flow.screening_check   # the check of the AI-assisted screen
uv run python -m chapter1.machine_readable.results        # data/machine_readable/results_v4_*/
uv run python -m chapter1.checks.draft_numbers <text.md>  # flags any number in a text that matches no output
```

The journal-policy library has its own extra and runs from its scripts folder:

```
uv sync --extra dev --extra policies
cd inputs/lit_review/venue_policies/scripts
uv run python score.py adjudicated && uv run python build_chapter_variables.py && uv run python extra_questions.py merge
```

## Data

**Sources.** The papers come from a search of Web of Science and Scopus on 19 March 2026. The records were screened
on their titles and abstracts, a random sample of 100 was drawn from those kept, and each sampled paper was read in
full, which left 92. The journal policies were read only from dated captures of the Wayback Machine and arquivo.pt,
never from the live sites. The bibliometric fields come from OpenAlex and Semantic Scholar (snapshot of 8 September
2026). The survey ran on Qualtrics.

**Human coders.** Three people, all authors of the study, scored the papers. The score files have four coder columns
because one coder's scores come from two rounds on different papers: `coder_1` (19 papers) and `coder_2` (57 papers)
are the same person, and no paper is in both. `coder_3` scored every paper and `coder_4` scored 29. Coders are not
named.

**Use of AI.** LLMs screened titles and abstracts, made a first reading of each paper's files for machine
readability, found and coded the journal policies, built the figures, and helped draft and review the text.
No LLM scored any paper: every rubric score is a human coder's. The authors verified the machine-readability readings
and the policy coding. The model, dates, and access route of each use are in Table S10 of the chapter, and the
settled outputs of each use are in `inputs/` and `data/`.

**Not shared.** The papers' own files (publisher text, supplements, and page images), the full archived policy pages,
the raw survey answers, and the abstracts and keywords of the database exports, which are licensed. The tests and
modules that need these files skip or stop with a stated reason when the files are absent.

## The decision log

`log/` holds the decision log of the study's workflow, recorded as the work was done with
[TRACE](https://github.com/Thru-Echoes/TRACE), an open-source protocol for recording decision provenance. Each entry
records a step or decision, who proposed it (the author or an AI model), and who accepted or revised it. The log is
readable by people and by software, and `log/README.md` describes its form and how entries are selected.

## Citation

Cite the chapter, and this repository as given in `CITATION.cff` (GitHub shows it under "Cite this repository").

## License

Code: MIT (`LICENSE`). Data and documentation: CC BY 4.0.
