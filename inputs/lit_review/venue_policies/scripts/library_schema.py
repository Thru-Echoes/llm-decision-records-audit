"""Output schemas for the modular venue-policy pipeline (schema version 4).

The pipeline codes each distinct policy text once and each paper once, then joins them by rule:
- PolicyForm: one per distinct AI-related excerpt of one policy page (a page version). A fixed slot per topic
  holds the verbatim clauses on that topic. Each clause carries its verbatim operative phrase ("must",
  "please add"), and verbs.py turns the phrase into a directive strength by a fixed word table. Coders never
  judge whether a clause is mandatory.
- PaperProfile: one per paper. Printed dates, reported AI uses, and what the paper discloses and where, each
  with a verbatim quote.
- PolicyCheck and PaperCheck: the checker's final form plus one resolution per slot the two coders differed on.
- DiscoveredPages: the page-discovery agent's list of candidate policy pages for one policy setter.

Exports: TOPICS, DISCLOSURE_TOPICS, CONDUCT_TOPICS, USES, PLACES, MARKERS, Clause, TopicSlot, Topics, Marker,
Markers, PolicyForm, UseFlag, ToolEntry, DegreeItem, LocationItem, PaperProfile, Resolution, PolicyCheck,
PaperCheck, FoundPage, DiscoveredPages, SCHEMA_VERSION.

No side effects on import.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "venue-policy-schema-4"

DISCLOSURE_TOPICS = ("disclose_use", "disclose_tool_name", "disclose_version", "disclose_provider",
                     "disclose_purpose", "disclose_prompts", "disclose_date_of_use", "disclose_sections_affected",
                     "disclose_verification", "disclosure_location", "declaration_statement")
CONDUCT_TOPICS = ("no_ai_author", "no_ai_images", "no_confidential_upload", "no_ai_as_cited_source",
                  "other_instruction")
TOPICS = DISCLOSURE_TOPICS + CONDUCT_TOPICS
MARKERS = ("defines_ai", "consequence_stated", "editor_discretion", "addresses_reviewers", "addresses_editors",
           "authors_responsible", "exempts_language_editing", "template_wording_given", "points_to_other_page",
           "covers_all_publisher_journals")

Use = Literal["writing", "translation", "research", "code", "images", "any", "unspecified"]
Place = Literal["methods", "acknowledgments", "declaration_section", "cover_letter_or_submission",
                "references_citation", "figure_caption", "other"]
USES = ("writing", "translation", "research", "code", "images", "any", "unspecified")
PLACES = ("methods", "acknowledgments", "declaration_section", "cover_letter_or_submission", "references_citation",
          "figure_caption", "other")
YesNo = Literal["yes", "no"]
YesNoUnclear = Literal["yes", "no", "unclear"]
Degree = Literal["full", "partial", "none", "unclear"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- policy ----------

class Clause(_Strict):
    """One sentence or sentence group of a policy text about one topic."""

    quote: str = Field(..., description="The clause copied exactly from the excerpt, 4 to 120 words")
    operative_phrase: str = Field(..., description="The words in the quote that carry the instruction, copied "
                                  "exactly, e.g. 'must', 'should be', 'please add', 'are encouraged to', 'may'")
    phrase_form: Literal["modal or directive word", "imperative", "declarative", "other"] = Field(
        ..., description="Grammatical form of the operative phrase")
    scope_quote: str = Field(..., description="The words that set which uses of AI the clause covers, copied "
                             "exactly, possibly from an earlier sentence the clause refers back to, or ''")
    scope_names_uses: Literal["yes", "no", "no scope wording"] = Field(
        ..., description="'yes' when scope_quote names kinds of use (writing, editing, data analysis, images), "
        "'no' when it refers only to the manuscript, paper or work in general, 'no scope wording' when "
        "scope_quote is ''")
    applies_to: list[Use] = Field(..., description="Uses of AI the clause covers, 'unspecified' when not said")
    excludes: list[Use] = Field(..., description="Uses the clause says it does not cover")
    places: list[Place] = Field(..., description="Places in a manuscript the clause names, empty when none")
    place_logic: Literal["any of", "all of", "not applicable"] = Field(..., description="")
    condition: str = Field(..., description="Any condition or exception in the clause, copied exactly, or ''")


class TopicSlot(_Strict):
    """Everything one page version says on one topic."""

    addressed: YesNo = Field(..., description="'yes' when at least one clause is listed")
    clauses: list[Clause] = Field(..., description="Every clause on this topic, one per distinct sentence")


class Topics(_Strict):
    """One slot per fixed topic. See agent/CODEBOOK_V3.md for each topic's definition."""

    disclose_use: TopicSlot
    disclose_tool_name: TopicSlot
    disclose_version: TopicSlot
    disclose_provider: TopicSlot
    disclose_purpose: TopicSlot
    disclose_prompts: TopicSlot
    disclose_date_of_use: TopicSlot
    disclose_sections_affected: TopicSlot
    disclose_verification: TopicSlot
    disclosure_location: TopicSlot
    declaration_statement: TopicSlot
    no_ai_author: TopicSlot
    no_ai_images: TopicSlot
    no_confidential_upload: TopicSlot
    no_ai_as_cited_source: TopicSlot
    other_instruction: TopicSlot


class Marker(_Strict):
    """A yes or no feature of the page version, with the quote for 'yes'."""

    value: YesNo = Field(..., description="")
    quote: str = Field(..., description="Exact quote for 'yes', '' for 'no'")


class Markers(_Strict):
    """Page-level features that describe how clear and enforceable the text is."""

    defines_ai: Marker = Field(..., description="The text says what counts as AI or generative AI")
    consequence_stated: Marker = Field(..., description="The text says what happens if authors do not comply")
    editor_discretion: Marker = Field(..., description="The text leaves a decision to editors or the journal")
    addresses_reviewers: Marker
    addresses_editors: Marker
    authors_responsible: Marker = Field(..., description="Authors are said to be responsible for AI output")
    exempts_language_editing: Marker = Field(..., description="Grammar or language editing is exempted")
    template_wording_given: Marker = Field(..., description="Example disclosure wording is given")
    points_to_other_page: Marker = Field(..., description="The text refers authors to another policy page")
    covers_all_publisher_journals: Marker = Field(..., description="The text says it applies to every journal "
                                                  "the publisher publishes")


class PolicyForm(_Strict):
    """One coder's form for one page version."""

    version_id: str = Field(..., description="As given in the input")
    has_author_ai_text: YesNo = Field(..., description="The excerpt says anything about authors' use of AI")
    topics: Topics
    markers: Markers
    notes: str = Field(..., description="Anything odd, and every judgment call")


# ---------- paper ----------

class UseFlag(_Strict):
    """Whether the paper reports one kind of AI use."""

    value: YesNoUnclear = Field(..., description="")
    quote: str = Field(..., description="Exact paper quote for 'yes', '' otherwise")


class ToolEntry(_Strict):
    """One AI tool the paper reports using."""

    name: str = Field(..., description="Tool or model as named in the paper")
    version_given: YesNo = Field(..., description="A model version or release is given")
    provider_given: YesNo = Field(..., description="The company or provider is given")
    date_of_use_given: YesNo = Field(..., description="When the tool was used or accessed is given")
    quote: str = Field(..., description="Exact paper quote naming the tool")


class DegreeItem(_Strict):
    """How completely the paper reports one item, over all reported tools or uses."""

    value: Degree = Field(..., description="")
    quote: str = Field(..., description="Exact paper quote for 'full' or 'partial', '' otherwise")


class LocationItem(_Strict):
    """Whether AI use is stated in one place of the paper."""

    value: YesNoUnclear = Field(..., description="")
    section_heading: str = Field(..., description="Heading as printed, '' for 'no'")
    quote: str = Field(..., description="Exact paper quote for 'yes', '' otherwise")


class PaperProfile(_Strict):
    """One coder's profile of one paper."""

    paper_key: str = Field(..., description="As given in the input")
    received_date: str = Field(..., description="As printed, YYYY-MM-DD or partial, or ''")
    revised_date: str = Field(..., description="")
    accepted_date: str = Field(..., description="")
    published_date: str = Field(..., description="")
    use_writing_editing: UseFlag
    use_translation: UseFlag
    use_data_processing: UseFlag
    use_content_generation_as_data: UseFlag
    use_code_generation: UseFlag
    use_images_figures: UseFlag
    use_llm_object_of_study: UseFlag
    use_llm_in_built_system: UseFlag
    use_literature_search_review: UseFlag
    use_other: str = Field(..., description="Any other use, '' when none")
    tools: list[ToolEntry]
    all_tools_named: DegreeItem
    versions_given: DegreeItem
    provider_given: DegreeItem
    date_of_use_given: DegreeItem
    parameters_given: DegreeItem
    prompts_disclosed: DegreeItem
    purpose_described: DegreeItem
    verification_described: DegreeItem
    sections_affected_described: DegreeItem
    in_methods: LocationItem
    in_acknowledgments: LocationItem
    in_declaration_section: LocationItem
    in_references: LocationItem
    in_figure_caption: LocationItem
    in_other_place: LocationItem
    ai_listed_as_author: YesNo
    ai_generated_images: YesNoUnclear
    supplement_referenced_not_in_text: YesNo = Field(..., description="The paper points to supplementary "
                                                     "material on AI use that is not in the text given")
    notes: str = Field(..., description="")


# ---------- checker ----------

class Resolution(_Strict):
    """The checker's account of one slot the coders differed on."""

    slot: str = Field(..., description="The slot name as listed in the differences")
    coder1: str = Field(..., description="")
    coder2: str = Field(..., description="")
    final: str = Field(..., description="")
    status: Literal["coder1 correct", "coder2 correct", "both wrong", "both acceptable", "unresolved"]
    reason: str = Field(..., description="One or two sentences")


class PolicyCheck(_Strict):
    """The checker's output for one page version."""

    final: PolicyForm
    resolutions: list[Resolution]
    notes: str


class PaperCheck(_Strict):
    """The checker's output for one paper."""

    final: PaperProfile
    resolutions: list[Resolution]
    notes: str


# ---------- discovery ----------

class FoundPage(_Strict):
    """One candidate page with policy text for authors' use of AI."""

    url: str = Field(..., description="Live URL")
    level: Literal["journal", "conference", "series", "society", "publisher", "platform"]
    applies_to: list[str] = Field(..., description="venue_ids the page applies to, or ['all'] for every venue "
                                  "of this policy setter")
    reason: str = Field(..., description="Why the page applies to these venues")


class DiscoveredPages(_Strict):
    """The discovery agent's output for one policy setter."""

    setter: str
    pages: list[FoundPage]
    notes: str
