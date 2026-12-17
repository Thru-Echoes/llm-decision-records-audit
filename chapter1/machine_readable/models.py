"""Data models for the machine-readability bundles. Pure definitions, no side effects.

Exports: FileEntry, PageEntry, Source, Manifest.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

FileKind = Literal["text", "image", "pdf", "word", "table", "video", "archive", "other"]
SourceKind = Literal["main", "supplement", "repository"]


class FileEntry(BaseModel):
    """One file inside a supplement folder or a repository snapshot."""

    path: str = Field(..., description="Path inside the source, relative to its folder in the bundle")
    size: int = Field(..., ge=0, description="Size in bytes")
    kind: FileKind = Field(..., description="Class of the file by its extension")
    sha256: str = Field(default="", description="Checksum of the saved copy; empty when the file was not downloaded")


class PageEntry(BaseModel):
    """One page of a PDF: how much text each extractor gets, and the images on it."""

    page: int = Field(..., ge=1, description="Page number, from 1")
    chars_pymupdf: int = Field(..., ge=0, description="Characters extracted by pymupdf")
    chars_pypdf: int = Field(..., ge=0, description="Characters extracted by pypdf")
    images: int = Field(..., ge=0, description="Embedded images drawn on the page")
    image_area_share: float = Field(..., ge=0, description="Share of the page area covered by images, 0 to 1")
    rendered: str = Field(default="", description="Path of the rendered page image in the bundle, when the page is rendered")
    drawings: int = Field(default=0, ge=0, description="Vector drawing operations on the page (boxes, rules, charts)")
    render_reason: str = Field(default="", description="Why the page was rendered: images, drawn shapes, little text")


class Source(BaseModel):
    """One source of the paper's record: the main text, a supplement file, or a linked repository."""

    kind: SourceKind = Field(..., description="main, supplement or repository")
    name: str = Field(..., description="File name, or the repository's normalized link")
    url: str = Field(default="", description="Link as found in the paper, for repositories")
    path: str = Field(default="", description="Where the saved copy sits in the bundle")
    folder: str = Field(default="", description="The bundle folder holding this source's extracted text and images")
    sha256: str = Field(default="", description="Checksum of the saved file; for a repository, of its file listing")
    retrieved: str = Field(default="", description="UTC time the copy was retrieved (repositories) or read (files)")
    status: str = Field(default="ok", description="ok, or why the source could not be saved (HTTP status, error)")
    detail: str = Field(default="", description="Extra facts, such as the commit of a repository snapshot")
    pages: list[PageEntry] = Field(default_factory=list, description="Per-page facts, for PDFs")
    files: list[FileEntry] = Field(default_factory=list, description="Files inside, for folders and repositories")


class Manifest(BaseModel):
    """Everything saved for one paper."""

    paper_key: str = Field(..., description="Paper key, such as PW13")
    record_index: str = Field(..., description="Record index of the paper's files in the fulltext folder")
    sources: list[Source] = Field(default_factory=list, description="Main text, supplements, repositories")
    links_found: list[str] = Field(default_factory=list, description="Repository and data links found in the text")
    link_context: dict[str, str] = Field(default_factory=dict, description="Text around each link, so a reader can "
                                         "tell the paper's own material from tools and data it cites")
    link_corrections: dict[str, str] = Field(default_factory=dict, description="Links corrected by hand from "
                                             "link_corrections.json: corrected link to the identifier as found")
