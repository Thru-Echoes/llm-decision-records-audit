"""Tests for the modular pipeline: verb table, excerpt versions, form validation, and the scoring join.

Run: python3 -m pytest tests/test_library.py -q (from venue_policies/).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from code_items import get_paper_slots, get_policy_errors, get_policy_slots  # noqa: E402
from fetch_library import get_excerpt, get_interval_ends, get_version_id  # noqa: E402
from library_schema import MARKERS, TOPICS, PolicyForm  # noqa: E402
from score import get_applicable, get_category, get_clause_status, get_item_columns, get_outcome  # noqa: E402
from build_chapter_variables import get_g4b_record, get_paper_variables, get_placement, get_sheet  # noqa: E402
from verbs import get_strength  # noqa: E402

EXCERPT = ("Use of Generative AI\nAuthors must disclose the use of generative AI tools in the Materials and Methods "
           "section, including the product name and version.\nPlease add a statement in the Acknowledgments "
           "naming the tool.\nAI tools cannot be listed as authors.")


def get_policy(**topics: list[dict[str, Any]]) -> dict[str, Any]:
    """Return a policy form dict with the given topic clauses and every other slot empty."""
    form: dict[str, Any] = {"version_id": "vtest", "has_author_ai_text": "yes" if topics else "no", "notes": "",
                            "topics": {t: {"addressed": "no", "clauses": []} for t in TOPICS},
                            "markers": {m: {"value": "no", "quote": ""} for m in MARKERS}}
    for t, cl in topics.items():
        form["topics"][t] = {"addressed": "yes", "clauses": cl}
    return form


def get_clause(quote: str, phrase: str, places: list[str] | None = None, logic: str = "not applicable",
               applies: list[str] | None = None, scope: str = "no scope wording") -> dict[str, Any]:
    """Return a clause dict."""
    return {"quote": quote, "operative_phrase": phrase, "phrase_form": "modal or directive word",
            "scope_quote": "" if scope == "no scope wording" else "in the preparation of a manuscript",
            "scope_names_uses": scope,
            "applies_to": applies or ["unspecified"], "excludes": [], "places": places or [],
            "place_logic": logic, "condition": ""}


def get_paper(**over: Any) -> dict[str, Any]:
    """Return a paper profile dict reporting research use of one tool, disclosed in Methods only."""
    p: dict[str, Any] = {"paper_key": "PX", "received_date": "", "revised_date": "", "accepted_date": "",
                         "published_date": "2025-01-10", "use_other": "", "tools": [
                             {"name": "ChatGPT", "version_given": "no", "provider_given": "yes",
                              "date_of_use_given": "no", "quote": "we used ChatGPT"}],
                         "ai_listed_as_author": "no", "ai_generated_images": "no",
                         "supplement_referenced_not_in_text": "no", "notes": ""}
    for f in ("use_writing_editing", "use_translation", "use_data_processing", "use_content_generation_as_data",
              "use_code_generation", "use_images_figures", "use_llm_object_of_study", "use_llm_in_built_system",
              "use_literature_search_review"):
        p[f] = {"value": "no", "quote": ""}
    p["use_data_processing"] = {"value": "yes", "quote": "q"}
    for f in ("all_tools_named", "versions_given", "provider_given", "date_of_use_given", "parameters_given",
              "prompts_disclosed", "purpose_described", "verification_described", "sections_affected_described"):
        p[f] = {"value": "none", "quote": ""}
    p["all_tools_named"] = {"value": "full", "quote": "q"}
    for f in ("in_methods", "in_acknowledgments", "in_declaration_section", "in_references", "in_figure_caption",
              "in_other_place"):
        p[f] = {"value": "no", "section_heading": "", "quote": ""}
    p["in_methods"] = {"value": "yes", "section_heading": "2. Methods", "quote": "q"}
    p.update(over)
    return p


def get_in_force(form: dict[str, Any]) -> list[dict[str, Any]]:
    """Return clauses in force as score.get_clauses builds them, from one form."""
    out = []
    for t in TOPICS:
        for c in form["topics"][t]["clauses"]:
            lv, label = get_strength(c["operative_phrase"], c["phrase_form"])
            out.append({"page_id": "p", "layer": "primary", "version_id": "vtest", "snapshot_id": "s", "topic": t,
                        "level": lv, "label": label, **c})
    return out


def test_verb_table_levels() -> None:
    assert get_strength("must", "modal or directive word") == (3, "obligation")
    assert get_strength("is required", "modal or directive word")[0] == 3
    assert get_strength("cannot be listed", "modal or directive word")[0] == 3
    assert get_strength("should", "modal or directive word")[0] == 2
    assert get_strength("may be required to", "modal or directive word") == (2, "hedged obligation")
    assert get_strength("Please add", "modal or directive word") == (2, "polite directive")
    assert get_strength("we recommend", "modal or directive word")[0] == 1
    assert get_strength("are encouraged to", "modal or directive word")[0] == 1
    assert get_strength("may", "modal or directive word")[0] == 0
    assert get_strength("Describe", "imperative") == (2, "imperative")
    assert get_strength("is disclosed", "declarative") == (None, "unclassified")


def test_excerpt_versions_ignore_whitespace_and_unrelated_text() -> None:
    page = "\n".join(["menu"] * 20 + ["Authors must disclose generative AI use."] + ["footer"] * 20)
    ex = get_excerpt(page)
    assert "generative AI" in ex and ex.count("menu") == 6
    assert get_version_id(ex) == get_version_id(ex.replace(" ", "  "))
    assert get_version_id(get_excerpt("\n".join(["no relevant text"] * 30))) == "none"


def test_interval_ends() -> None:
    assert get_interval_ends("2024-02") == ("2024-02-01", "2024-02-29")
    assert get_interval_ends("2025") == ("2025-01-01", "2025-12-31")
    assert get_interval_ends("2025-03-04") == ("2025-03-04", "2025-03-04")


def test_policy_form_validation_rejects_paraphrase_and_bad_phrase() -> None:
    good = get_policy(disclose_use=[get_clause("Authors must disclose the use of generative AI tools in the "
                                               "Materials and Methods section", "must")])
    assert get_policy_errors(PolicyForm.model_validate(good), "vtest", EXCERPT) == []
    para = get_policy(disclose_use=[get_clause("Authors are required to disclose generative AI tools", "required")])
    assert any("not verbatim" in e for e in get_policy_errors(PolicyForm.model_validate(para), "vtest", EXCERPT))
    phrase = get_policy(disclose_use=[get_clause("Authors must disclose the use of generative AI tools in the "
                                                 "Materials and Methods section", "shall")])
    assert any("operative_phrase" in e for e in get_policy_errors(PolicyForm.model_validate(phrase), "vtest", EXCERPT))
    flag = get_policy()
    flag["has_author_ai_text"] = "yes"
    assert any("has_author_ai_text" in e for e in get_policy_errors(PolicyForm.model_validate(flag), "vtest", EXCERPT))


def test_policy_slots_use_word_table_strength() -> None:
    f = get_policy(disclose_use=[get_clause("x", "must"), get_clause("y", "we recommend")])
    assert get_policy_slots(f)["disclose_use.strength_max"] == "3"
    f2 = get_policy(disclose_use=[get_clause("y", "we recommend")])
    assert get_policy_slots(f2)["disclose_use.strength_max"] == "1"


def test_three_readings_split_obligation_from_request() -> None:
    """Methods disclosure is an obligation, the Acknowledgments line is a request."""
    form = get_policy(
        disclose_use=[get_clause("m", "must")],
        disclosure_location=[get_clause("m", "must", ["methods"], "any of"),
                             get_clause("a", "we recommend", ["acknowledgments"], "any of")])
    clauses = get_in_force(form)
    paper = get_paper()
    strict, _ = get_outcome(clauses, paper, 3, "policy text found")
    broad, _ = get_outcome(clauses, paper, 1, "policy text found")
    assert (strict, broad) == ("meets", "misses")
    assert get_category(strict, broad) == "meets obligations, misses softer requests"
    paper_ack = get_paper(in_acknowledgments={"value": "yes", "section_heading": "Acknowledgments", "quote": "q"})
    assert get_category(get_outcome(clauses, paper_ack, 3, "policy text found")[0],
                        get_outcome(clauses, paper_ack, 1, "policy text found")[0]) == "meets everything asked"
    paper_none = get_paper(in_methods={"value": "no", "section_heading": "", "quote": ""},
                           in_other_place={"value": "yes", "section_heading": "Intro", "quote": "q"})
    assert get_category(get_outcome(clauses, paper_none, 3, "policy text found")[0],
                        get_outcome(clauses, paper_none, 1, "policy text found")[0]) == "misses an obligation"


def test_all_of_location_and_unobservable_places() -> None:
    c = {"topic": "disclosure_location", "places": ["methods", "acknowledgments"], "place_logic": "all of"}
    assert get_clause_status(c, get_paper()) == "partly met"
    c2 = {"topic": "disclosure_location", "places": ["cover_letter_or_submission"], "place_logic": "any of"}
    assert get_clause_status(c2, get_paper()) == "not assessable"


def test_supplement_not_read_makes_missing_item_unclear() -> None:
    c = {"topic": "disclose_date_of_use"}
    assert get_clause_status(c, get_paper()) == "not met"
    assert get_clause_status(c, get_paper(supplement_referenced_not_in_text="yes")) == "unclear"


def test_applicability_respects_uses_and_exclusions() -> None:
    uses = {"writing"}
    assert get_applicable({"applies_to": ["research"], "excludes": []}, uses, set()) == "no"
    assert get_applicable({"applies_to": ["unspecified"], "excludes": []}, uses, set()) == "yes"
    assert get_applicable({"applies_to": ["any"], "excludes": ["writing"]}, uses, set()) == "no"
    assert get_applicable({"applies_to": ["research"], "excludes": []}, set(), {"research"}) == "unclear"


def test_permission_wording_never_creates_requirement() -> None:
    form = get_policy(disclose_use=[get_clause("x", "may")])
    out, _ = get_outcome(get_in_force(form), get_paper(in_methods={"value": "no", "section_heading": "", "quote": ""}),
                         1, "policy text found")
    assert out == "no requirement at this strength"


def test_paper_slots_normalise_tool_names() -> None:
    p = get_paper(tools=[{"name": "Chat GPT", "version_given": "no", "provider_given": "no",
                          "date_of_use_given": "no", "quote": "q"}])
    assert get_paper_slots(p)["tools"] == "chatgpt"


def test_inline_wording_override_applies_only_to_adjudicated_source() -> None:
    from score import get_level
    c = {"operative_phrase": "In your Methods", "phrase_form": "other"}
    assert get_level(c, "vany", "final") == (None, "unclassified")
    level, label = get_level(c, "vany", "adjudicated")
    assert level == 2 and label.endswith("[inline]")



def test_inline_wording_override_with_quote_contains_regrades_only_that_sentence() -> None:
    """The bare answer "No." is an exemption after a disclosure question and a prohibition after a use question."""
    from score import get_level
    yes = {"operative_phrase": "No.", "phrase_form": "declarative",
           "quote": "Am I required to acknowledge use of Writefull in my manuscript? No."}
    other = {**yes, "quote": "Can I use AI to enhance photographs in my manuscript? No."}
    assert get_level(yes, "vany", "adjudicated") == (0, "exemption [inline]")
    assert get_level(other, "vany", "adjudicated") == (None, "unclassified")

def test_wide_scope_reading_widens_only_general_scope_wording() -> None:
    """A clause scoped by "preparation of a manuscript" widens to research use, one that names writing does not."""
    form = get_policy(disclose_use=[get_clause("m", "must", applies=["writing"], scope="no")],
                      disclosure_location=[get_clause("m", "must", ["methods", "acknowledgments"], "all of",
                                                      applies=["writing"], scope="no")])
    clauses = get_in_force(form)
    assert get_outcome(clauses, get_paper(), 3, "policy text found")[0] == "no requirement at this strength"
    assert get_outcome(clauses, get_paper(), 3, "policy text found", wide_scope=True)[0] == "partly meets"
    general = get_in_force(get_policy(disclosure_location=[get_clause("m", "must", ["methods", "acknowledgments"],
                                                                      "all of", scope="no")]))
    assert get_outcome(general, get_paper(), 3, "policy text found")[0] == "partly meets"
    assert get_outcome(general, get_paper(), 3, "policy text found", narrow_scope=True)[0] == \
        "no requirement at this strength"
    named = get_in_force(get_policy(disclosure_location=[get_clause("m", "must", ["methods", "acknowledgments"],
                                                                    "all of", applies=["writing"], scope="yes")]))
    assert get_outcome(named, get_paper(), 3, "policy text found", wide_scope=True)[0] == \
        "no requirement at this strength"


def test_product_details_implies_version_only_in_name_plus_version_reading() -> None:
    from score import get_with_implied
    form = get_policy(disclose_tool_name=[get_clause("authors are required to provide the GenAI tool's product details", "are required to")])
    clauses = get_in_force(form)
    paper = get_paper(versions_given={"value": "none", "quote": ""})
    assert get_outcome(clauses, paper, 2, "policy text found")[0] == "meets"
    assert get_outcome(get_with_implied(clauses), paper, 2, "policy text found")[0] == "misses"


def test_publisher_page_counts_in_main_reading_only_when_it_claims_every_journal(tmp_path: Any) -> None:
    import score
    row = {"layer": "secondary", "status": "ok", "version_id": "vx"}
    yes = get_policy()
    yes["markers"]["covers_all_publisher_journals"] = {"value": "yes", "quote": "For journals published by X"}
    orig = score.get_form
    try:
        score.get_form = lambda kind, source, item: yes  # type: ignore[assignment]
        assert score.get_row_layer(row, "final") == "publisher-wide"
        score.get_form = lambda kind, source, item: get_policy()  # type: ignore[assignment]
        assert score.get_row_layer(row, "final") == "secondary"
    finally:
        score.get_form = orig
    assert score.get_row_layer({**row, "layer": "primary"}, "final") == "primary"


def test_negated_and_contingent_wording_never_reads_as_obligation() -> None:
    """Exemptions, consequence statements and later requests contain obligation words but impose nothing."""
    for phrase in ("does not need to be declared", "typically do not require", "isn't required", "need not",
                   "may not be required", "is optional", "non-mandatory"):
        assert get_strength(phrase, "modal or directive word") == (0, "exemption"), phrase
    assert get_strength("could lead to rejection", "modal or directive word") == (0, "consequence statement")
    assert get_strength("may be asked to", "modal or directive word") == (0, "contingent request")
    assert get_strength("not required but recommended", "modal or directive word")[0] == 1
    assert get_strength("may also need to", "modal or directive word") == (2, "hedged obligation")


def test_prohibitions_restrictions_and_capability_statements() -> None:
    assert get_strength("can\u2019t be listed", "modal or directive word")[0] == 3
    assert get_strength("mustn't", "modal or directive word")[0] == 3
    assert get_strength("won't be accepted", "modal or directive word")[0] == 3
    assert get_strength("may only", "modal or directive word") == (3, "obligation (restriction)")
    assert get_strength("should never", "modal or directive word") == (2, "expectation (prohibition)")
    assert get_strength("cannot provide", "modal or directive word") == (None, "unclassified")
    assert get_strength("can prevent", "modal or directive word") == (None, "unclassified")
    assert get_strength("Please see", "modal or directive word") == (0, "navigation")


def test_exemption_and_prohibition_in_disclosure_topic_go_to_review() -> None:
    from score import get_review_kind
    assert get_review_kind({"level": 0, "label": "exemption"}) == "exemption in a disclosure topic"
    assert get_review_kind({"level": 3, "label": "obligation (prohibition)"}).startswith("obligation (prohibition)")
    assert get_review_kind({"level": None, "label": "unclassified"}) == "unclassified wording"
    assert get_review_kind({"level": 3, "label": "obligation"}) == ""


def test_two_forces_in_one_phrase_go_to_review() -> None:
    for phrase in ("should only be used", "must disclose, but sharing prompts is optional",
                   "must disclose because nondisclosure could lead to rejection"):
        assert get_strength(phrase, "modal or directive word") == (None, "mixed wording"), phrase
    assert get_strength("Please consult your Institutional Review Board", "modal or directive word")[0] == 2


class FakeBatchClient:
    """Stands in for the paid Batch API: answers each request line with a scripted output per round."""

    def __init__(self, replies: dict[str, list[str]]) -> None:
        self.replies, self.inputs, self.created = replies, {}, 0
        outer = self

        class Files:
            def create(self, file: Any, purpose: str) -> Any:
                name, body = file
                outer.inputs[name] = [__import__("json").loads(x) for x in body.decode().splitlines()]
                return type("F", (), {"id": name})()

            def content(self, file_id: str) -> Any:
                import json
                rows = []
                for line in outer.inputs[file_id.removeprefix("out:")]:
                    text = outer.replies[line["custom_id"]].pop(0)
                    body = {"output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
                            "usage": {"input_tokens": 10, "output_tokens": 5}}
                    rows.append(json.dumps({"custom_id": line["custom_id"],
                                            "response": {"status_code": 200, "body": body}}))
                return type("C", (), {"text": "\n".join(rows)})()

        class Batches:
            def create(self, input_file_id: str, **_: Any) -> Any:
                outer.created += 1
                return type("B", (), {"id": input_file_id})()

            def retrieve(self, batch_id: str) -> Any:
                return type("B", (), {"status": "completed", "output_file_id": f"out:{batch_id}",
                                      "error_file_id": None, "request_counts": None, "errors": None})()

        self.files, self.batches = Files(), Batches()


def test_batch_forms_feed_validation_errors_back_in_a_second_round(tmp_path: Path, monkeypatch: Any) -> None:
    import llm
    from pydantic import BaseModel

    class Form(BaseModel):
        word: str

    monkeypatch.setattr(llm, "BATCH_DIR", tmp_path)
    monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
    client = FakeBatchClient({"a": ['{"word": "bad"}', '{"word": "good"}'], "b": ['{"word": "good"}']})
    jobs = [llm.BatchJob(key=k, task="t", item_id=k, instructions="i", user_input="u", model_cls=Form,
                         check=lambda f: [] if f.word == "good" else ["word must be good"]) for k in ("a", "b")]
    out = llm.get_batch_forms(client, "trial", jobs)  # type: ignore[arg-type]
    assert out["a"].accepted and out["a"].attempts == 2 and out["a"].form == {"word": "good"}
    assert out["b"].accepted and out["b"].attempts == 1
    assert client.created == 2 and [x["custom_id"] for x in client.inputs["trial_r2.jsonl"]] == ["a"]
    second = client.inputs["trial_r2.jsonl"][0]["body"]["input"]
    assert second[-2]["role"] == "assistant" and "word must be good" in second[-1]["content"]
    assert out["a"].usage["input"] == 20 and (tmp_path / "trial.done.json").exists()


def test_batch_forms_resume_an_open_batch_instead_of_resubmitting(tmp_path: Path, monkeypatch: Any) -> None:
    import json
    import llm
    from pydantic import BaseModel

    class Form(BaseModel):
        word: str

    monkeypatch.setattr(llm, "BATCH_DIR", tmp_path)
    monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
    client = FakeBatchClient({"a": ['{"word": "good"}']})
    client.inputs["trial_r1.jsonl"] = [{"custom_id": "a"}]
    state = {"keys": ["a"], "round": 1, "batch_id": "trial_r1.jsonl", "started": 0, "forms": {}, "done": [],
             "conv": {"a": [{"role": "user", "content": "u"}]}, "attempts": {"a": 1},
             "usage": {"a": {"input": 0, "cached_input": 0, "output": 0, "reasoning": 0}}, "errors": {"a": ["x"]}}
    (tmp_path / "trial.json").write_text(json.dumps(state))
    job = llm.BatchJob(key="a", task="t", item_id="a", instructions="i", user_input="u", model_cls=Form,
                       check=lambda f: [])
    out = llm.get_batch_forms(client, "trial", [job])  # type: ignore[arg-type]
    assert out["a"].accepted and client.created == 0


def test_batch_line_uses_the_strict_schema_of_the_form() -> None:
    import llm
    from library_schema import PolicyForm
    job = llm.BatchJob(key="k", task="t", item_id="i", instructions="ins", user_input="u", model_cls=PolicyForm,
                       check=lambda f: [])
    line = llm.get_batch_line(job, [{"role": "user", "content": "u"}])
    assert line["url"] == "/v1/responses" and line["body"]["model"] == llm.MODEL
    fmt = line["body"]["text"]["format"]
    assert fmt["type"] == "json_schema" and fmt["strict"] is True and fmt["name"] == "PolicyForm"


def test_scope_override_narrows_an_image_section_sentence_only_in_the_adjudicated_source() -> None:
    from score import get_scoped
    c = {"quote": "If this is done, such use must be described in a reproducible manner in the methods section.",
         "applies_to": ["research", "images"]}
    assert get_scoped(c, "adjudicated")["applies_to"] == ["images"]
    assert get_scoped(c, "final")["applies_to"] == ["research", "images"]
    other = {"quote": "Authors must disclose the use of AI in the methods section.", "applies_to": ["research"]}
    assert get_scoped(other, "adjudicated") == other


def test_open_list_reading_covers_uses_the_open_list_does_not_name() -> None:
    """IEEE's 'including but not limited to text, figures, images, and code' covers research use only when read
    as an open list."""
    c = get_clause("m", "shall", ["acknowledgments"], "any of", applies=["writing", "images", "code"], scope="yes")
    c["scope_quote"] = "content generated by AI in a paper (including but not limited to text, figures, images, and code)"
    clauses = get_in_force(get_policy(disclosure_location=[c]))
    assert get_outcome(clauses, get_paper(), 3, "policy text found")[0] == "no requirement at this strength"
    assert get_outcome(clauses, get_paper(), 3, "policy text found", open_list=True)[0] == "misses"


@pytest.mark.skipif(not any((Path(__file__).resolve().parents[2] / "papers" / "fulltext").glob("*.pdf")),
                    reason="the papers' own files (publisher text) are not shared")
def test_pdf_capture_is_converted_to_text_not_decoded_as_html() -> None:
    """A captured policy PDF must yield its text; decoding its bytes as html gave noise that matched AI terms."""
    import fetch_snapshots as fs
    pdf = min((p for p in (Path(__file__).resolve().parents[2] / "papers" / "fulltext").glob("*.pdf")
               if p.read_bytes()[:5] == b"%PDF-"), key=lambda p: p.stat().st_size)
    resp = type("R", (), {"headers": {"Content-Type": "application/pdf"}, "content": pdf.read_bytes()})()
    body = fs.get_decoded(resp)  # type: ignore[arg-type]
    assert body.startswith(fs.PDF_MARK) and "%PDF" not in body[:50]
    text = fs.get_text(body)
    assert len(text.split()) > 50 and "\x00" not in text


def test_liberal_reading_accepts_a_disclosure_in_another_place_but_not_a_missing_detail() -> None:
    """A paper that discloses in Methods meets an acknowledgments-only or dedicated-statement rule under the liberal
    reading, still misses a required version, and meets everything under the any-disclosure upper bound."""
    place = {"topic": "disclosure_location", "places": ["acknowledgments"], "place_logic": "any of"}
    statement = {"topic": "declaration_statement"}
    version = {"topic": "disclose_version"}
    paper = get_paper()
    assert get_clause_status(place, paper) == "not met" and get_clause_status(statement, paper) == "not met"
    assert get_clause_status(place, paper, "liberal") == "met"
    assert get_clause_status(statement, paper, "liberal") == "met"
    assert get_clause_status(version, paper, "liberal") == "not met"
    assert get_clause_status(version, paper, "any disclosure") == "met"
    silent = get_paper(in_methods={"value": "no", "section_heading": "", "quote": ""})
    assert get_clause_status(place, silent, "liberal") == "not met"


def test_item_columns_take_the_strongest_applying_wording_and_the_worst_status() -> None:
    """Two applying version clauses give the obligation and the worse status; a clause that applies only through an
    unclear use gives "unclear scope"; a topic with no applying clause is "not asked" and counts nowhere."""
    assessed = [{"topic": "disclose_version", "applicable": "yes", "level": 2, "status": "met"},
                {"topic": "disclose_version", "applicable": "yes", "level": 3, "status": "partly met"},
                {"topic": "disclose_prompts", "applicable": "unclear", "level": 2, "status": "unclear"},
                {"topic": "disclose_purpose", "applicable": "no", "level": 3, "status": "not applicable"}]
    out = get_item_columns(assessed)
    assert out["ask_disclose_version"] == "obligation" and out["gave_disclose_version"] == "partly met"
    assert out["ask_disclose_prompts"] == "unclear scope" and out["gave_disclose_prompts"] == ""
    assert out["ask_disclose_purpose"] == "not asked"
    assert out["n_items_asked"] == 1 and out["n_items_asked_obligation"] == 1


def test_placement_is_judged_without_leniency_and_blank_without_policy_text() -> None:
    """C3 is "not as asked" when a place or statement rule is missed, even though liberal scoring accepts it."""
    base = {"V1_policy_present": "disclosure rule"}
    assert get_placement({**base, "gave_strict_disclosure_location": "met"}) == "as asked"
    assert get_placement({**base, "gave_strict_disclosure_location": "met",
                          "gave_strict_declaration_statement": "not met"}) == "not as asked"
    assert get_placement({**base, "gave_strict_disclosure_location": "not assessable"}) == "cannot tell"
    assert get_placement(base) == "no placement rule"
    assert get_placement({"V1_policy_present": "no policy text"}) == ""


def test_record_reading_of_g4b_needs_two_record_items_beyond_meeting_everything() -> None:
    """G4b_record gives 2 only for a paper that meets everything and reports two of version, prompts, verification."""
    def form(*full: str) -> dict[str, Any]:
        return {i: {"value": "full" if i in full else "none"}
                for i in ("versions_given", "prompts_disclosed", "verification_described")}
    assert get_g4b_record("2", "meets everything asked", form("versions_given", "prompts_disclosed")) == "2"
    assert get_g4b_record("2", "meets everything asked", form("versions_given")) == "1"
    assert get_g4b_record("2", "meets obligations, misses softer requests", form(*form())) == "1"
    assert get_g4b_record("0", "misses an obligation", form()) == "0"
    assert get_g4b_record("NA", "no policy text", form()) == "NA"


def test_chapter_variables_on_the_real_adjudicated_outputs() -> None:
    """End to end on the scored library: one row per paper, B2-002 outside the chapter, compliance counts equal to
    the score summary, item columns blank exactly when there is no policy text, and B2-025 flagged as a paper whose
    category changed after submission."""
    import json
    from models import DATA
    rows = get_paper_variables("adjudicated", get_sheet())
    assert len(rows) == 93 and {r["paper_key"] for r in rows if r["in_chapter"] == "no"} == {"B2-002"}
    summary = json.loads((DATA / "library" / "out" / "adjudicated" / "summary.json").read_text())
    from collections import Counter
    assert dict(Counter(r["C1_compliance"] for r in rows)) == summary["paper_category_liberal"]
    for r in rows:
        found = r["V1_policy_present"] in ("disclosure rule", "AI text, no disclosure rule")
        assert (r["asked_disclose_use"] != "") == found, r["paper_key"]
        assert r["year"] in ("2024", "2025", "2026") and r["paper_type"], r["paper_key"]
    b = next(r for r in rows if r["paper_key"] == "B2-025")
    assert b["C5_changed_since_received"] == "different" and "disclose_date_of_use" in b["C2_items_missed"]
