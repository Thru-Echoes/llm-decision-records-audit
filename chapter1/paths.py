"""Locations of the saved inputs the package reads, relative to this package. Pure constants, no side effects.

The inputs are under inputs/ and are only read. They keep the layout they had beside the package where the analysis
was built (lit_review/). The paper texts and supplements (lit_review/papers/fulltext) and the
bundles built from them are publisher content and are not shared, so the modules that read them run only where those
files exist. Outputs are written under this package's data folder.
"""

from __future__ import annotations

from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
MANUSCRIPT = PACKAGE / "inputs"  # saved inputs, copied with the layout they had beside the package
LIT = MANUSCRIPT / "lit_review"
FULLTEXT = LIT / "papers" / "fulltext"
SCORE_SHEET = LIT / "scores" / "final-scores-sept-2026" / "coder_3_scores_2026-09-15.xlsx"
DATA = PACKAGE / "data"
MR_DATA = DATA / "machine_readable"
BUNDLES = MR_DATA / "bundles"
EXCLUDED = {"B2-002"}  # not in the chapter: its generative model is not a language model

# Inputs of the combined exploratory dataset (chapter1/explore), all read-only
COMBINED_CELLS = LIT / "scores" / "final-scores-nov-2026" / "combined_cells.csv"  # the 17 combined human scores
USABLE_PAPERS = LIT / "papers" / "batch2" / "combined_usable_papers.csv"  # paper metadata for the 93 audited papers
SECOND_SHEET = LIT / "scores" / "single_coder_review_2026-11" / "second-human-codes-nov-15-2026.xlsx"  # second coder
VENUE_VARS = LIT / "venue_policies" / "data" / "library" / "out" / "chapter" / "paper_variables.csv"
VENUE_EXTRA = LIT / "venue_policies" / "data" / "library" / "extra_questions" / "out" / "paper_answers.csv"
AUTHOR_AGG = LIT / "author_metrics" / "snapshots" / "2026-09-08" / "paper_author_aggregates.csv"
EXPLORE_DATA = DATA / "explore"
