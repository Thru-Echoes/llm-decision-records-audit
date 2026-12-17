"""Tests of the machine-readability results (results.py): the seeded choice of the counted reading for the check
papers, the per-paper result from a settled reading, and the counts built from several results. The last test builds
the results from the real run folders when they are on disk."""

from __future__ import annotations

import json

import pytest

from chapter1.machine_readable.results import (CUT_MARK, AnswerSource, get_check_assignment, get_fisher_two_sided,
                                               get_mr_row, get_mr_tables, get_paper_result, get_repos_cut, get_results,
                                               get_sources, get_tables)
from chapter1.machine_readable.schema import FindingsV4
from chapter1.paths import BUNDLES, MR_DATA

PACKET = "Methods\nWe prompted the model with: Classify each record into one class.\nTemperature was 0.2.\n"


def get_findings(prompt_form: str, prompt_cov: str, code_cov: str = "none") -> FindingsV4:
    """Return a small settled reading: a prompt in the given form and coverage, settings partial, no output."""
    item = {"part": "prompt", "source": "main", "where": "main p. 3", "form": prompt_form, "own_material": True,
            "evidence_quote": "Classify each record into one class." if prompt_form == "text" else "",
            "evidence_note": "the prompt", "coverage": prompt_cov, "coverage_reason": "as printed"}
    setting = {"part": "settings", "source": "main", "where": "main p. 3", "form": "text", "own_material": True,
               "evidence_quote": "Temperature was 0.2.", "evidence_note": "temperature", "coverage": "partial",
               "coverage_reason": "no model version"}
    parts = [{"part": "prompt", "coverage": prompt_cov, "reason": "r", "form": prompt_form},
             {"part": "output", "coverage": "none", "reason": "r", "form": "not_given"},
             {"part": "code", "coverage": code_cov, "reason": "r", "form": "text" if code_cov != "none" else "not_given"},
             {"part": "settings", "coverage": "partial", "reason": "r", "form": "text"}]
    return FindingsV4.model_validate({"paper_key": "PX", "items": [item, setting], "links": [],
                                      "images_viewed": ["main p. 3"], "packet_read": "all", "notes": "", "parts": parts})


def test_check_assignment_is_seeded_and_uses_both_pipelines() -> None:
    """The counted pipeline of the check papers is fixed by the seed and not all one pipeline."""
    a = get_check_assignment()
    assert a == get_check_assignment() and set(a) == {"PW13", "B2-061", "B2-058"}
    assert set(a.values()) == {"claude", "openai"}


def test_a_part_given_only_as_a_picture_is_not_machine_readable() -> None:
    """A likely complete prompt only in a picture is given under both readings and unreadable under both."""
    src = AnswerSource(paper="PX", pipeline="claude", review_path="", counted=True)
    r = get_paper_result(src, get_findings("image", "likely_complete"), PACKET, [{"label": "main p. 3", "path": "x"}], 2)
    assert r.given_liberal["prompt"] and r.given_conservative["prompt"]
    assert r.unreadable_liberal["prompt"] and r.unreadable_conservative["prompt"]
    assert r.given_liberal["settings"] and not r.given_conservative["settings"] and not r.unreadable_liberal["settings"]
    assert r.narrow and r.quotes_not_verbatim == 0 and r.images_not_viewed == 0 and r.changes == 2


def test_tables_count_only_the_counted_readings_and_cross_check_the_rest() -> None:
    """Counts use the counted readings; an uncounted second reading of a paper appears only in the cross-check."""
    img = [{"label": "main p. 3", "path": "x"}]
    rows = [get_paper_result(AnswerSource(paper="PA", pipeline="claude", review_path="", counted=True),
                             get_findings("text", "partial"), PACKET, img, 0),
            get_paper_result(AnswerSource(paper="PB", pipeline="openai", review_path="", counted=True),
                             get_findings("image", "likely_complete", code_cov="partial"), PACKET, img, 0),
            get_paper_result(AnswerSource(paper="PB", pipeline="claude", review_path="", counted=False),
                             get_findings("image", "partial"), PACKET, img, 0)]
    t = get_tables(rows)
    assert t["papers"] == 2 and t["by_pipeline_papers"] == {"claude": 1, "openai": 1}
    assert t["given_liberal"]["prompt"] == 2 and t["given_conservative"]["prompt"] == 1
    assert t["unreadable_liberal"]["prompt"] == 1 and t["any_part_unreadable_liberal"] == 1
    assert t["coverage"]["code"] == {"none": 1, "description_only": 0, "example_only": 0, "partial": 1,
                                     "likely_complete": 0}
    # PB: prompt (likely complete vs partial) and code (partial vs none) differ in coverage; only code differs in form
    assert t["cross_check"]["PB"]["status_agree"] == 2 and t["cross_check"]["PB"]["form_agree"] == 3


@pytest.mark.skipif(not (MR_DATA / "full_v4_plan.json").exists(), reason="run plan not on disk")
def test_sources_cover_every_chapter_paper_once() -> None:
    """On the real plan, every chapter paper has exactly one counted reading, and the check papers one more."""
    plan = json.loads((MR_DATA / "full_v4_plan.json").read_text())
    src = get_sources(plan)
    counted = [s.paper for s in src if s.counted]
    assert len(counted) == len(set(counted)) == plan["counts"]["total"] == 92
    assert sorted(s.paper for s in src if not s.counted) == sorted(plan["check_v4_both"])


def test_fisher_exact_matches_known_values() -> None:
    """The two-sided Fisher exact p-value matches the textbook values: the tea-tasting table [[3, 1], [1, 3]] gives
    34/70, and [[8, 2], [1, 5]] gives 0.0350 (as scipy.stats.fisher_exact returns)."""
    assert abs(get_fisher_two_sided(3, 1, 1, 3) - 34 / 70) < 1e-12
    assert abs(get_fisher_two_sided(8, 2, 1, 5) - 0.034965) < 1e-6
    assert get_fisher_two_sided(5, 0, 5, 0) == 1.0


def test_repos_cut_names_each_cut_repository_once_and_splits_own_from_cited() -> None:
    """A repository counts as cut when its section holds the cap marker; a repository without the marker does not.
    A paper whose own repository is cut is listed apart from one where only a cited repository is cut."""
    cut = f"{CUT_MARK}80000 characters; later text files not shown]"
    packet = ("## main\ntext\n## repository github:acme/own\n### file a.py\nx\n" + cut + "\n"
              "## repository github:acme/cited\n### file b.py\ny\n## repository github:acme/lib\n" + cut + "\n")
    assert get_repos_cut(packet) == ["github:acme/own", "github:acme/lib"]
    assert get_repos_cut("## main\n" + cut + "\n") == []  # a marker outside any repository section names nothing
    img = [{"label": "main p. 3", "path": "x"}]
    own = FindingsV4.model_validate({**get_findings("text", "partial").model_dump(), "links": [
        {"link": "github:acme/own", "own_material": True, "reason": "the paper's code"}]})
    rows = [get_paper_result(AnswerSource(paper="PA", pipeline="claude", review_path="", counted=True),
                             own, PACKET + packet, img, 0),
            get_paper_result(AnswerSource(paper="PB", pipeline="openai", review_path="", counted=True),
                             get_findings("text", "partial"), PACKET + packet, img, 0),
            get_paper_result(AnswerSource(paper="PC", pipeline="openai", review_path="", counted=True),
                             get_findings("text", "partial"), PACKET, img, 0)]
    c = get_tables(rows)["repo_text_cut"]
    assert c == {"papers": 2, "papers_own_repo_cut": ["PA"], "papers_only_cited_cut": ["PB"]}


@pytest.mark.skipif(not BUNDLES.exists(), reason="the papers' own files (publisher text) are not shared")
def test_repo_text_cut_on_the_real_packets_matches_the_marker_count() -> None:
    """On the real run, the papers counted as having a cut repository are exactly the counted papers whose packet
    holds the cap marker, and every one is either an own-repository cut or a cited-only cut."""
    results, missing = get_results(get_sources())
    assert not missing
    with_marker = sorted(r.paper for r in results if r.counted
                         and CUT_MARK in (BUNDLES / r.paper / "packet_v4.md").read_text(errors="replace"))
    c = get_tables(results)["repo_text_cut"]
    assert c["papers"] == len(with_marker)
    assert sorted(c["papers_own_repo_cut"] + c["papers_only_cited_cut"]) == with_marker


def test_mr_tables_count_the_fullest_version_of_parts_with_content() -> None:
    """A part with content counts as blocked when its fullest version is not text; a part described only (no content)
    is left out; the narrow measure takes M1 and M2 only, the broad one M1 to M4."""
    img = [{"label": "main p. 3", "path": "x"}]
    rows = [get_paper_result(AnswerSource(paper="PA", pipeline="claude", review_path="", counted=True),
                             get_findings("text", "partial"), PACKET, img, 0),
            get_paper_result(AnswerSource(paper="PB", pipeline="openai", review_path="", counted=True),
                             get_findings("image", "partial"), PACKET, img, 0),
            get_paper_result(AnswerSource(paper="PC", pipeline="openai", review_path="", counted=True),
                             get_findings("image", "description_only"), PACKET, img, 0)]
    t = get_mr_tables(rows)
    assert t["parts"]["prompt"] == {"with_content": 2, "text": 1, "M1": 1, "M2": 0, "M3": 0, "M4": 0, "blocked": 1,
                                    "example_only_parts": 0, "example_blocked": 0}
    assert t["narrow"] == t["broad"] == 1 and t["papers_broad"] == ["PB"]
    assert t["papers_by_mechanism"]["M1"] == 1


@pytest.mark.skipif(not BUNDLES.exists(), reason="the papers' own files (publisher text) are not shared")
def test_mr_broad_measure_on_the_real_run_equals_the_full_tables() -> None:
    """On the real run, the machine-readability broad measure equals the full tables' count of papers with a given
    part only in an unreadable form, and each part's blocked count equals the full tables' unreadable count."""
    results, _ = get_results(get_sources())
    full, mr = get_tables(results), get_mr_tables(results)
    assert mr["broad_incl_examples"] == full["any_part_unreadable_liberal"]
    assert all(mr["parts"][p]["blocked"] + mr["parts"][p]["example_blocked"] == full["unreadable_liberal"][p]
               for p in mr["parts"])
    assert all(mr["parts"][p]["with_content"] + mr["parts"][p]["example_only_parts"] == full["given_liberal"][p]
               for p in mr["parts"])
    assert mr["narrow"] <= mr["broad"] <= mr["broad_incl_examples"] <= mr["any_place_broad"]
    assert mr["example_only"] == mr["broad_incl_examples"] - mr["broad"]


def test_examples_are_counted_apart_and_a_human_answer_overrides_the_reader() -> None:
    """A part the reader judged an illustrative example is blocked but counted apart from the main measure; a human
    answer that the part is the study's own moves it into the main measure, and one that the text can be copied
    unblocks it."""
    img = [{"label": "main p. 3", "path": "x"}]
    ex = get_paper_result(AnswerSource(paper="PE", pipeline="claude", review_path="", counted=True),
                          get_findings("image", "example_only"), PACKET, img, 0)
    row = get_mr_row(ex)
    assert row["prompt_role"] == "example" and not row["narrow"] and row["example_only"] and row["narrow_incl_examples"]
    own = get_mr_row(ex, {("PE", "prompt"): {"role": "own", "picture_only": "Yes", "text_copy": "No"}})
    assert own["narrow"] and own["prompt_human_checked"] and not own["example_only"]
    copied = get_mr_row(ex, {("PE", "prompt"): {"role": "own", "picture_only": "No", "text_copy": ""}})
    assert not copied["narrow"] and not copied["broad_incl_examples"]
