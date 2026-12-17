"""Output schema for the venue AI-policy coding agents (version 2).

An agent submits primitives only. Every G4a and G4b value, every alternative definition, every count and every
outcome category is computed afterwards by derive.py from these primitives, so agents never emit a value a rule
could compute.

One VenueRecord per venue holds:
- pages_consulted: every candidate page, the routes that found it, and the captures listed and read,
- requirements: the ledger of policy clauses about authors' AI use, each with its normative force, the uses it
  applies to, its location logic, whether a published paper can show it was met, and a verbatim quote,
- policy_rows: one per target date, naming the captures in force and the requirement ids in force, plus the
  descriptive policy columns that are not requirements,
- paper_rows: one per paper, with printed dates, reported AI uses, what is disclosed, and an assessment of every
  requirement in force on any of the paper's target dates.
The column definitions are in agent/CODEBOOK.md.

Exports: Evidence, PageConsulted, Requirement, PolicyRow, Assessment, PaperRow, VenueRecord, Resolution,
CheckerRecord, FLAG_VOCABULARY, REQUIREMENT_KINDS, USES, PLACES, SCHEMA_VERSION.

No side effects on import.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "venue-policy-schema-2"

PolicyTri = Literal["yes", "no", "not mentioned", "unknown"]
PaperTri = Literal["yes", "no", "unclear"]
Degree = Literal["full", "partial", "none", "unclear"]

FLAG_VOCABULARY = (
    "no_on_or_before_capture", "capture_gap_over_180_days", "archive_unreachable", "page_url_changed",
    "pages_conflict", "date_imprecise", "paper_dates_missing", "paper_text_incomplete",
    "supplement_or_repository_not_read", "statement_contradicts_methods", "ai_use_possibly_undisclosed",
    "policy_ambiguous", "venue_resolution_uncertain", "retrospective_repository_content", "other",
)
REQUIREMENT_KINDS = (
    "disclose_use", "disclose_tool_name", "disclose_version", "disclose_provider", "disclose_purpose",
    "disclose_prompts", "disclose_date_of_use", "disclose_sections_affected", "disclose_verification",
    "disclose_other", "disclosure_location", "declaration_statement", "no_ai_author", "no_ai_images",
    "no_confidential_upload", "other_conduct",
)
USES = ("writing", "translation", "research", "code", "images", "any", "unspecified")
PLACES = ("methods", "acknowledgments", "declaration_section", "cover_letter_or_submission",
          "references_citation", "figure_caption", "other")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(_Strict):
    """One verbatim quote supporting one or more coded values."""

    supports: list[str] = Field(..., description="Column names or requirement ids this quote supports")
    source_id: str = Field(..., description="A snapshot_id, or the paper_key for paper text")
    location: str = Field(..., description="Heading or section the quote is under")
    quote: str = Field(..., description="Exact characters copied from the source, 6 to 150 words")


class PageConsulted(_Strict):
    """One candidate policy page and how it was found."""

    url: str = Field(..., description="Live URL of the page")
    level: Literal["journal", "conference", "series", "society", "publisher", "other"] = Field(..., description="")
    found_by: list[Literal["venue_site_navigation", "web_search", "publisher_policy_index", "paper_text", "other"]] = Field(
        ..., description="Routes that reached this page")
    captures_listed: Literal["yes", "no captures", "archive unreachable"] = Field(..., description="")
    snapshot_ids: list[str] = Field(..., description="Captures read for this page")
    notes: str = Field(..., description="")


class Requirement(_Strict):
    """One clause in a policy text about what authors must, should, may or must not do with AI."""

    req_id: str = Field(..., description="Short id unique in this record, e.g. R1")
    kind: Literal[REQUIREMENT_KINDS] = Field(..., description="What the clause is about")  # type: ignore[valid-type]
    modality: Literal["mandatory", "recommended", "permitted", "exempted", "prohibited"] = Field(..., description="")
    applies_to: list[Literal[USES]] = Field(..., description="Uses of AI the clause covers")  # type: ignore[valid-type]
    excludes: list[Literal[USES]] = Field(..., description="Uses the clause says it does not cover")  # type: ignore[valid-type]
    places: list[Literal[PLACES]] = Field(..., description="For disclosure_location: places named")  # type: ignore[valid-type]
    place_logic: Literal["any of", "all of", "not applicable"] = Field(..., description="")
    observable_in_paper: Literal["yes", "no"] = Field(..., description="Can a published paper show it was met")
    condition: str = Field(..., description="Any condition or exception the clause states, verbatim, or ''")
    wording: str = Field(..., description="The clause, verbatim, as in the evidence quote")
    snapshot_ids: list[str] = Field(..., description="Captures in which this clause appears")
    evidence: list[Evidence] = Field(..., description="At least one policy quote")


class PolicyRow(_Strict):
    """The policy text observed for a venue at or before one target date."""

    target: str = Field(..., description="R2024, R2025, R2026, or <paper_key>:received|accepted|published|published_end")
    target_date: str = Field(..., description="ISO date, YYYY-MM-DD")
    snapshot_ids: list[str] = Field(..., description="Latest capture on or before the date, one per governing page")
    later_snapshot_ids: list[str] = Field(..., description="Captures after the date read for context only")
    page_coverage: Literal["complete", "incomplete"] = Field(..., description="Every governing page had a readable capture")
    requirement_ids: list[str] = Field(..., description="Ledger requirements present in these captures")
    p_policy_text_found: Literal["yes", "no", "unknown"] = Field(..., description="")
    p_policy_levels: list[str] = Field(..., description="")
    p_dedicated_ai_section: PolicyTri = Field(..., description="")
    p_addresses_reviewers: PolicyTri = Field(..., description="")
    p_addresses_editors: PolicyTri = Field(..., description="")
    p_authors_responsible: PolicyTri = Field(..., description="")
    p_covers_writing: PolicyTri = Field(..., description="")
    p_covers_research_use: PolicyTri = Field(..., description="")
    p_excludes_research_use: PolicyTri = Field(..., description="")
    p_covers_code: PolicyTri = Field(..., description="")
    p_covers_images: PolicyTri = Field(..., description="")
    p_exempts_language_editing: PolicyTri = Field(..., description="")
    p_template_wording_given: PolicyTri = Field(..., description="")
    p_restrict_peer_review: PolicyTri = Field(..., description="")
    p_restrict_citing_ai_as_source: PolicyTri = Field(..., description="")
    p_editor_discretion: PolicyTri = Field(..., description="")
    p_consequences_stated: PolicyTri = Field(..., description="")
    p_stated_policy_date: str = Field(..., description="As printed, or ''")
    flags: list[str] = Field(..., description="")
    notes: str = Field(..., description="")
    evidence: list[Evidence] = Field(..., description="Quotes for every yes and no value above")


class Assessment(_Strict):
    """One paper against one requirement."""

    req_id: str = Field(..., description="")
    applicable: Literal["yes", "no", "unclear"] = Field(..., description="Does the clause apply to this paper's uses")
    applicability_reason: str = Field(..., description="One sentence")
    status: Literal["met", "partly met", "not met", "unclear", "not assessable", "not applicable"] = Field(
        ..., description="")
    evidence: list[Evidence] = Field(..., description="Paper quotes for met or partly met, and for not met where possible")


class PaperRow(_Strict):
    """One paper: dates, reported AI uses, disclosure, and its assessments."""

    paper_key: str = Field(..., description="")
    received_date: str = Field(..., description="As printed, ISO, partial allowed, or ''")
    revised_date: str = Field(..., description="")
    accepted_date: str = Field(..., description="")
    published_date: str = Field(..., description="")
    u_writing_editing: PaperTri = Field(..., description="")
    u_translation: PaperTri = Field(..., description="")
    u_data_processing: PaperTri = Field(..., description="")
    u_content_generation_as_data: PaperTri = Field(..., description="")
    u_code_generation: PaperTri = Field(..., description="")
    u_images_figures: PaperTri = Field(..., description="")
    u_llm_object_of_study: PaperTri = Field(..., description="")
    u_llm_in_built_system: PaperTri = Field(..., description="")
    u_literature_search_review: PaperTri = Field(..., description="")
    u_other: str = Field(..., description="")
    d_tools_named: list[str] = Field(..., description="")
    d_all_reported_tools_named: Degree = Field(..., description="")
    d_versions_given: Degree = Field(..., description="")
    d_provider_given: Degree = Field(..., description="")
    d_access_dates_given: Degree = Field(..., description="")
    d_parameters_given: Degree = Field(..., description="")
    d_prompts_disclosed: Degree = Field(..., description="")
    d_prompts_location: list[Literal["main text", "supplement", "repository", "none"]] = Field(..., description="")
    d_purpose_described: Degree = Field(..., description="")
    d_verification_described: Degree = Field(..., description="")
    d_ai_statement_present: PaperTri = Field(..., description="")
    d_ai_statement_section: str = Field(..., description="")
    d_ai_statement_scope: Literal["writing only", "research use", "both", "denies any use", "other", "none"] = Field(
        ..., description="")
    d_statement_contradicts_methods: PaperTri = Field(..., description="")
    d_ai_in_acknowledgments: PaperTri = Field(..., description="")
    d_ai_in_methods: PaperTri = Field(..., description="")
    d_ai_cited_in_references: PaperTri = Field(..., description="")
    d_repository_linked: PaperTri = Field(..., description="")
    d_repository_read: Literal["yes", "no", "not linked"] = Field(..., description="")
    assessments: list[Assessment] = Field(..., description="One per requirement in force on any target of this paper")
    flags: list[str] = Field(..., description="")
    notes: str = Field(..., description="")
    evidence: list[Evidence] = Field(..., description="Quotes for U values yes and D values full or partial")


class VenueRecord(_Strict):
    """Everything one coding agent reports for one venue."""

    schema_version: str = Field(..., description=f"Must be {SCHEMA_VERSION}")
    venue_id: str = Field(..., description="")
    venue_name: str = Field(..., description="")
    publisher: str = Field(..., description="")
    policy_setter: str = Field(..., description="")
    policy_setter_reason: str = Field(..., description="")
    pages_consulted: list[PageConsulted] = Field(..., description="")
    requirements: list[Requirement] = Field(..., description="")
    policy_rows: list[PolicyRow] = Field(..., description="")
    paper_rows: list[PaperRow] = Field(..., description="")
    flags: list[str] = Field(..., description="")
    notes: str = Field(..., description="")


class Resolution(_Strict):
    """The checker's account of one cell it decided."""

    row: str = Field(..., description="'venue', a policy target, a paper_key, or '<paper_key>/<kind>' for assessments")
    column: str = Field(..., description="")
    run1_value: str = Field(..., description="")
    run2_value: str = Field(..., description="")
    final_value: str = Field(..., description="")
    status: Literal["run1 correct", "run2 correct", "both wrong", "both acceptable", "unresolved",
                    "agreement overturned"] = Field(..., description="")
    reason: str = Field(..., description="")
    evidence: list[Evidence] = Field(..., description="")


class CheckerRecord(_Strict):
    """The checker's output for one venue: a full final record plus the account of each decided cell."""

    schema_version: str = Field(..., description="")
    venue_id: str = Field(..., description="")
    final_record: VenueRecord = Field(..., description="The corrected record, in the coder schema")
    resolutions: list[Resolution] = Field(..., description="One per listed difference, plus each overturned agreement")
    coverage_check: str = Field(..., description="What the checker searched for pages both coders may have missed")
    flags: list[str] = Field(..., description="")
    notes: str = Field(..., description="")
