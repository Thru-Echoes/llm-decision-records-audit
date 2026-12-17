"""Output format of the machine-readability reading passes and reviews, shared by every model. Pure definitions.

A reading pass returns Findings: every part of the paper's AI-use record it found (prompts, outputs, code, settings),
where each sits, the form it takes, and evidence; how each linked repository relates to the paper; and the parts the
paper does not provide anywhere. A review returns a Review: the settled Findings and every change it made, with a
reason. The mechanism codes of the definition (M1 to M4) are derived from the form by code (get_mechanism), never
taken from a model.

Version 2 (FindingsV2, ReviewV2) adds, per item, how complete what the paper gives is (coverage, with a reason), and
per answer the pictures the reader viewed and the packet it read; the parts not given are derived from the items, not
declared. Version 1 is kept so the outputs of the first pilot still read.

Version 3 (FindingsV3, ReviewV3) adds the reader's overall verdict for each part across the whole study (parts): a
study that used several prompts and gives only some of them is partial, even when one of them is given in full.

Exports: Part, Form, Coverage, Item, ItemV2, LinkCall, Findings, FindingsV2, FindingsV3, PartVerdict, Change, Review,
ReviewV2, ReviewV3, PartVerdictV4, FindingsV4, ReviewV4, COVERAGE_ORDER, get_mechanism, get_strict_schema.

Version 4 (FindingsV4, ReviewV4) adds to each part's verdict the form of the most complete version the paper gives
(form), so machine readability is reported per part. A chart or table drawn from model outputs is not an output in
image form; only the model's own generated content shown only as a picture is.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Part = Literal["prompt", "output", "code", "settings"]
Form = Literal["text", "image", "text_not_extractable", "video_or_app", "not_retrievable"]
MECHANISM: dict[str, str] = {"text": "", "image": "M1", "text_not_extractable": "M2", "video_or_app": "M3",
                             "not_retrievable": "M4"}


class Strict(BaseModel):
    """Base model that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid")


class Item(Strict):
    """One part of the AI-use record, in one place, in one form."""

    part: Part = Field(..., description="prompt, output (model output reported as a result or used as data), code (for the AI step), or settings (model settings and configuration)")
    source: Literal["main", "supplement", "repository"] = Field(..., description="Where it sits")
    where: str = Field(..., description="Exact location: page and figure or table, supplement file and page, or repository and file path, as named in the packet")
    form: Form = Field(..., description="text: software can read it as text; image: only inside an image; text_not_extractable: printed as text but it does not extract intact; video_or_app: only in a video or an interactive application; not_retrievable: linked but software cannot retrieve it (login, request only, dead link, offline)")
    own_material: bool = Field(..., description="True when it is the paper's own record; false for tools, models or datasets the paper only cites")
    evidence_quote: str = Field(..., description="A short verbatim quote from the packet text that shows the item, or an empty string when the item exists only inside an image")
    evidence_note: str = Field(..., description="What the item is and why it has this form, at most 300 characters")


class LinkCall(Strict):
    """How one linked repository or host relates to the paper."""

    link: str = Field(..., description="The link as named in the packet, such as figshare:29399987")
    own_material: bool = Field(..., description="True when the link holds the paper's own code, prompts, outputs or data")
    reason: str = Field(..., description="Why, from the text around the link, at most 200 characters")


class Findings(Strict):
    """Everything one reading pass found for one paper."""

    paper_key: str = Field(..., description="The paper key given in the packet")
    items: list[Item] = Field(..., description="Every part of the AI-use record found, one item per place and form")
    links: list[LinkCall] = Field(..., description="One entry per link listed in the packet")
    absent_parts: list[Part] = Field(..., description="Parts the paper does not provide anywhere in the packet")
    notes: str = Field(..., description="Anything a checker should know, at most 500 characters")


class Change(Strict):
    """One change a review made to a reading pass."""

    action: Literal["kept", "corrected", "removed", "added"] = Field(..., description="What the review did")
    item: str = Field(..., description="The item concerned, as part, source and where")
    reason: str = Field(..., description="Why, with the evidence, at most 300 characters")


class Review(Strict):
    """A review of one reading pass: the settled findings and every change."""

    settled: Findings = Field(..., description="The findings after review")
    changes: list[Change] = Field(..., description="Every change made; items left as they were need no entry")


Coverage = Literal["likely_complete", "partial", "example_only", "description_only"]
COVERAGE_ORDER = ["none", "description_only", "example_only", "partial", "likely_complete"]  # weakest to strongest


class ItemV2(Item):
    """An item with how complete it is."""

    coverage: Coverage = Field(..., description="likely_complete: the reader judges this is probably the whole part as used (a full prompt template, a whole script, all outputs); partial: verbatim but only an excerpt, an opening or some of it; example_only: an illustrative example (for instance a question a user might ask), not the part as used in the study; description_only: the paper describes it without giving its wording or content")
    coverage_reason: str = Field(..., description="Why this coverage, from the text, at most 300 characters; a complete part can never be proven, so say what makes it likely or not")


class FindingsV2(Strict):
    """Everything one reading pass found for one paper, version 2."""

    paper_key: str = Field(..., description="The paper key given in the packet")
    items: list[ItemV2] = Field(..., description="Every part of the AI-use record found, one item per place and form")
    links: list[LinkCall] = Field(..., description="One entry per link listed in the packet")
    images_viewed: list[str] = Field(..., description="The label of every picture viewed, exactly as listed")
    packet_read: str = Field(..., description="'all' when every line of the packet text was read; otherwise the line ranges read")
    notes: str = Field(..., description="Anything a checker should know, at most 500 characters")


class ReviewV2(Strict):
    """A review of one version-2 reading pass."""

    settled: FindingsV2 = Field(..., description="The findings after review")
    changes: list[Change] = Field(..., description="Every change made; items left as they were need no entry")


PartCoverage = Literal["none", "description_only", "example_only", "partial", "likely_complete"]


class PartVerdict(Strict):
    """The reader's overall verdict on one part across the whole study."""

    part: Part = Field(..., description="prompt, output, code or settings")
    coverage: PartCoverage = Field(..., description="none: never mentioned; description_only, example_only, partial or likely_complete as for items, but judged across everything the study used: likely_complete only if everything the study used for this part appears to be given")
    reason: str = Field(..., description="Why, naming what is given and what is missing, at most 300 characters")


class FindingsV3(FindingsV2):
    """Version 3: the version-2 findings plus one overall verdict per part."""

    parts: list[PartVerdict] = Field(..., description="Exactly four verdicts, one each for prompt, output, code and settings")


class ReviewV3(Strict):
    """A review of one version-3 reading pass."""

    settled: FindingsV3 = Field(..., description="The findings after review")
    changes: list[Change] = Field(..., description="Every change made; items and verdicts left as they were need no entry")


PartForm = Literal["text", "image", "text_not_extractable", "video_or_app", "not_retrievable", "not_given"]


class PartVerdictV4(PartVerdict):
    """A version-3 part verdict plus the form of the most complete version given."""

    form: PartForm = Field(..., description="The form of the most complete version of this part the paper gives: text, image, text_not_extractable, video_or_app, not_retrievable, or not_given when coverage is none or description_only")


class FindingsV4(FindingsV2):
    """Version 4: version-2 findings plus one verdict per part with its form."""

    parts: list[PartVerdictV4] = Field(..., description="Exactly four verdicts, one each for prompt, output, code and settings")


class ReviewV4(Strict):
    """A review of one version-4 reading pass."""

    settled: FindingsV4 = Field(..., description="The findings after review")
    changes: list[Change] = Field(..., description="Every change made; items and verdicts left as they were need no entry")


def get_mechanism(form: str) -> str:
    """Return the mechanism code (M1 to M4, or empty for readable text) of a form. Pure."""
    return MECHANISM[form]


def get_strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Return the JSON schema of a model in the strict form structured-output APIs accept: every object closed and
    every property required, no defaults or titles. Pure."""
    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:  # strict schemas allow no other keywords beside a reference
                return {"$ref": node["$ref"]}
            node = {k: walk(v) for k, v in node.items() if k not in ("default", "title")}
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
            return node
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node
    return walk(model.model_json_schema())
