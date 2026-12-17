"""Pydantic v2 records for the venue AI-policy table.

Exports: Venue, PaperDate, CandidateUrl, Snapshot, VenueYearFields, VenueYearRow, and the path constants
ROOT, DATA, SNAPSHOTS, PASSES used by every script in this folder.

No side effects on import.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[2]
DATA = ROOT / "data"
SNAPSHOTS = ROOT / "snapshots"
PASSES = ROOT / "passes"
INDEX_CSV = REPO / "manuscript/motivation_background/chapter_evidence_2026-09/audited_papers_93_index.csv"

REFERENCE_DATES = ("2024-07-01", "2025-07-01", "2026-03-01")

YesNo = Literal["yes", "no", "not mentioned"]


class Venue(BaseModel):
    """One distinct publication venue among the 93 papers."""

    venue_id: str = Field(..., description="Stable slug for the normalized venue name")
    venue_name: str = Field(..., description="Normalized venue name")
    original_strings: list[str] = Field(..., description="Venue strings exactly as they appear in the index")
    venue_kind: Literal["journal", "proceedings"] = Field(..., description="Journal or proceedings series")
    publisher: str = Field(..., description="Publisher of the venue")
    policy_setter: str = Field(..., description="Body whose authorship policy applies (publisher or society)")
    resolution_source: str = Field(..., description="Where the publisher and policy-setter resolution came from")
    paper_keys: list[str] = Field(..., description="Paper keys published in this venue")
    document_types: list[str] = Field(..., description="Document types of those papers")
    years: list[int] = Field(..., description="Years in which the venue published one of the papers")


class PaperDate(BaseModel):
    """Publication date of one paper, from Crossref or the paper PDF."""

    paper_key: str = Field(..., description="Paper key from the index")
    doi: str = Field(..., description="DOI from the index")
    published_online: str = Field(default="", description="Crossref published-online date, ISO, may be partial")
    published_print: str = Field(default="", description="Crossref published-print date, ISO, may be partial")
    publication_date: str = Field(..., description="Earliest of online and print, ISO")
    date_precision: Literal["day", "month", "year"] = Field(..., description="Precision of publication_date")
    source: Literal["crossref", "pdf"] = Field(..., description="Where the date came from")
    flag: str = Field(default="", description="Why the date needs a check, empty when none")


class CandidateUrl(BaseModel):
    """One URL that may hold a venue's AI policy, with how it was found."""

    venue_id: str = Field(..., description="Venue the URL belongs to")
    level: Literal["journal", "publisher", "society", "conference"] = Field(..., description="Policy level of the page")
    url: str = Field(..., description="Live URL")
    route: str = Field(..., description="How the URL was found: curated, search, or both")
    note: str = Field(default="", description="Free text about the URL")


class Snapshot(BaseModel):
    """One saved archived (or live) copy of a candidate URL."""

    venue_id: str = Field(..., description="Venue the snapshot is filed under")
    url: str = Field(..., description="Live URL that was archived")
    archive: Literal["wayback", "arquivo", "live"] = Field(..., description="Archive that served the copy")
    timestamp: str = Field(..., description="Archive timestamp YYYYMMDDhhmmss, or retrieval time for live")
    archive_url: str = Field(..., description="URL the text was fetched from")
    text_path: str = Field(..., description="Path of the saved text, relative to the venue_policies folder")
    n_chars: int = Field(..., description="Length of the saved text")
    has_ai_terms: bool = Field(..., description="Whether the text matches the AI keyword pattern")


class VenueYearFields(BaseModel):
    """The fields one extraction pass reads from one policy text. Describes the text, never judges it."""

    has_genai_author_policy: Literal["yes", "no", "no text obtained"] = Field(
        ..., description="Whether the text has a policy on authors' use of generative AI or LLMs"
    )
    passages: list[str] = Field(default_factory=list, description="Verbatim generative-AI passages, about 150 words max")
    passage_locations: list[str] = Field(default_factory=list, description="Heading or location of each passage")
    disclosure: Literal["required", "recommended", "not mentioned"] = Field(..., description="Disclosure status")
    disclose_tool_name: YesNo = Field(..., description="Tool name must be disclosed")
    disclose_tool_version: YesNo = Field(..., description="Tool version must be disclosed")
    disclose_purpose: YesNo = Field(..., description="Purpose or manner of use must be disclosed")
    disclose_prompts: YesNo = Field(..., description="Prompts must be disclosed")
    disclose_other: str = Field(default="", description="Anything else the text names for disclosure, verbatim-ish")
    location_methods: YesNo = Field(..., description="Disclosure location: methods")
    location_acknowledgments: YesNo = Field(..., description="Disclosure location: acknowledgments")
    location_cover_letter: YesNo = Field(..., description="Disclosure location: cover letter or submission")
    location_declaration: YesNo = Field(..., description="Disclosure location: a dedicated declaration section")
    location_other: str = Field(default="", description="Any other location named")
    scope: Literal["writing and editing only", "any use in the research", "specific uses named", "unspecified"] = Field(
        ..., description="What uses the policy covers"
    )
    restrict_ai_author: YesNo = Field(..., description="AI may not be an author")
    restrict_ai_images: YesNo = Field(..., description="AI-generated images are restricted")
    restrict_peer_review: YesNo = Field(..., description="AI use in peer review is restricted")
    restrict_other: str = Field(default="", description="Any other restriction")
    stated_effective_date: str = Field(default="", description="Effective or updated date printed in the text, verbatim")


class VenueYearRow(BaseModel):
    """One pass's reading of the policy text in force for a venue on one reference date."""

    venue_id: str = Field(..., description="Venue")
    reference_date: str = Field(..., description="Reference date or a paper's publication date")
    level: str = Field(..., description="Policy level of the page read")
    url: str = Field(..., description="Live URL")
    archive: str = Field(..., description="Archive that served the snapshot")
    timestamp: str = Field(..., description="Snapshot timestamp")
    archive_url: str = Field(..., description="Snapshot URL")
    text_path: str = Field(..., description="Saved text path")
    flag: str = Field(default="", description="Flag, for example blank-and-flagged: no on-or-before snapshot")
    pass_id: Literal["A", "B"] = Field(..., description="Extraction pass")
    fields: VenueYearFields = Field(..., description="Extracted fields")
