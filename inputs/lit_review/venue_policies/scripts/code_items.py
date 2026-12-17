"""Code policy page versions and papers: two independent coders, then a checker on the slots they differ on.

Two kinds of item:
- policy: one distinct AI excerpt (data/library/versions/<version_id>.txt), coded into a PolicyForm with
  agent/v3/POLICY_CODER.md,
- paper: one paper text, coded into a PaperProfile with agent/v3/PAPER_CODER.md.

For each item, coder1 and coder2 run as separate calls with no shared context. Their forms are reduced to
comparable slots (get_policy_slots, get_paper_slots). When the slots agree, coder1's form is the final form.
When they differ, one checker call (agent/v3/CHECKER.md, high reasoning effort) receives the source, both
forms and the differing slots, and returns the final form with one resolution per slot. Every form is
validated: quotes must be verbatim in the source, operative phrases verbatim in their clause, slot flags
consistent with their contents.

Outputs under data/library/<kind>_codes/: coder1/, coder2/, checker/ (raw CallResult per item) and final/
(the final form per item), plus differences.json (the differing slots per item).

Exports: get_policy_slots, get_paper_slots, get_policy_errors, get_paper_errors, main.

Side effects: OpenAI API calls and the files above.

With --batch, the coder calls and then the checker calls go through the Batch API (half price, results within
the batch window), using the same instructions, schemas and validation.

Run: python3 code_items.py policy|paper [setter,...] [--only coder1|coder2|checker] [--batch]
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from agent_harness import get_paper_path
from library_schema import DISCLOSURE_TOPICS, MARKERS, TOPICS, PaperCheck, PaperProfile, PolicyCheck, PolicyForm
from llm import BatchJob, CallResult, get_batch_forms, get_client, get_form
from models import DATA, ROOT
from verbs import get_strength

LIB = DATA / "library"
AGENT = ROOT / "agent" / "v3"
WORKERS = 16
USE_FIELDS = ("use_writing_editing", "use_translation", "use_data_processing", "use_content_generation_as_data",
              "use_code_generation", "use_images_figures", "use_llm_object_of_study", "use_llm_in_built_system",
              "use_literature_search_review")
DEGREE_FIELDS = ("all_tools_named", "versions_given", "provider_given", "date_of_use_given", "parameters_given",
                 "prompts_disclosed", "purpose_described", "verification_described", "sections_affected_described")
LOCATION_FIELDS = ("in_methods", "in_acknowledgments", "in_declaration_section", "in_references",
                   "in_figure_caption", "in_other_place")


def get_squashed(s: str) -> str:
    """Return s lower-cased without whitespace and with quote marks and dashes unified, for verbatim checks."""
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace("­", "")
    return re.sub(r"\s+", "", s).lower()


def get_quote_errors(where: str, quote: str, source: str, min_words: int = 4) -> list[str]:
    """Return problems with one quote against the squashed source text."""
    if not quote.strip():
        return [f"{where}: quote is empty"]
    if "[...]" in quote or "..." in quote or "…" in quote:
        return [f"{where}: quote contains an ellipsis or '[...]'; quote one continuous passage"]
    n = len(quote.split())
    if n < min_words or n > 160:
        return [f"{where}: quote has {n} words, needs {min_words} to 120"]
    if get_squashed(quote) not in source:
        return [f"{where}: quote is not verbatim in the source: {quote[:120]!r}"]
    return []


# ---------- policy ----------

def get_policy_errors(form: PolicyForm, version_id: str, excerpt: str) -> list[str]:
    """Return every problem with a policy form for one version."""
    src = get_squashed(excerpt)
    errs = [] if form.version_id == version_id else [f"version_id must be {version_id}"]
    any_addressed = False
    for topic in TOPICS:
        slot = getattr(form.topics, topic)
        if (slot.addressed == "yes") != bool(slot.clauses):
            errs.append(f"{topic}: addressed is {slot.addressed!r} but {len(slot.clauses)} clauses are listed")
        any_addressed |= bool(slot.clauses)
        for i, c in enumerate(slot.clauses):
            w = f"{topic}.clauses[{i}]"
            errs += get_quote_errors(w, c.quote, src)
            if not c.operative_phrase.strip() or get_squashed(c.operative_phrase) not in get_squashed(c.quote):
                errs.append(f"{w}: operative_phrase {c.operative_phrase!r} is not in the clause quote")
            if c.scope_quote and get_squashed(c.scope_quote) not in src:
                errs.append(f"{w}: scope_quote is not verbatim in the source")
            if (c.scope_names_uses == "no scope wording") != (not c.scope_quote.strip()):
                errs.append(f"{w}: scope_names_uses is 'no scope wording' exactly when scope_quote is ''")
            if c.condition and get_squashed(c.condition) not in src:
                errs.append(f"{w}: condition is not verbatim in the source")
            if topic == "disclosure_location" and (not c.places or c.place_logic == "not applicable"):
                errs.append(f"{w}: a disclosure_location clause needs places and a place_logic")
            if c.places and c.place_logic == "not applicable":
                errs.append(f"{w}: places are listed, so place_logic must be 'any of' or 'all of'")
            if not c.applies_to:
                errs.append(f"{w}: applies_to is empty; use 'unspecified' when the clause names no use")
    if (form.has_author_ai_text == "yes") != any_addressed:
        errs.append("has_author_ai_text must be 'yes' exactly when at least one topic is addressed")
    for m in MARKERS:
        mk = getattr(form.markers, m)
        if mk.value == "yes":
            errs += get_quote_errors(f"markers.{m}", mk.quote, src, min_words=3)
        elif mk.quote:
            errs.append(f"markers.{m}: quote must be '' when value is 'no'")
    return errs


def get_policy_slots(form: dict[str, Any]) -> dict[str, str]:
    """Return the comparable slots of a policy form: per topic addressed, strength, uses, places, and markers."""
    out = {"has_author_ai_text": form["has_author_ai_text"]}
    for topic in TOPICS:
        cl = form["topics"][topic]["clauses"]
        out[f"{topic}.addressed"] = form["topics"][topic]["addressed"]
        levels = [get_strength(c["operative_phrase"], c["phrase_form"])[0] for c in cl]
        known = [lv for lv in levels if lv is not None]
        out[f"{topic}.strength_max"] = (str(max(known)) if known else "unclassified" if levels else "none")
        out[f"{topic}.applies_to"] = ",".join(sorted({u for c in cl for u in c["applies_to"]}))
        out[f"{topic}.excludes"] = ",".join(sorted({u for c in cl for u in c["excludes"]}))
        out[f"{topic}.scope_names_uses"] = ",".join(sorted({c.get("scope_names_uses", "") for c in cl}))
        if topic == "disclosure_location":
            out[f"{topic}.places"] = ";".join(sorted({f"{c['place_logic']}:{','.join(sorted(c['places']))}"
                                                      for c in cl}))
    for m in MARKERS:
        out[f"markers.{m}"] = form["markers"][m]["value"]
    return out


# ---------- paper ----------

def get_paper_errors(form: PaperProfile, paper_key: str, text: str) -> list[str]:
    """Return every problem with a paper profile."""
    src = get_squashed(text)
    errs = [] if form.paper_key == paper_key else [f"paper_key must be {paper_key}"]
    for f in ("received_date", "revised_date", "accepted_date", "published_date"):
        v = getattr(form, f)
        if v and not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", v):
            errs.append(f"{f}: {v!r} is not YYYY-MM-DD, YYYY-MM, YYYY or ''")
    for f in USE_FIELDS:
        u = getattr(form, f)
        if u.value == "yes":
            errs += get_quote_errors(f, u.quote, src)
    for i, t in enumerate(form.tools):
        errs += get_quote_errors(f"tools[{i}]", t.quote, src, min_words=2)
    for f in DEGREE_FIELDS:
        d = getattr(form, f)
        if d.value in ("full", "partial"):
            errs += get_quote_errors(f, d.quote, src, min_words=2)
    for f in LOCATION_FIELDS:
        loc = getattr(form, f)
        if loc.value == "yes":
            errs += get_quote_errors(f, loc.quote, src)
            if not loc.section_heading.strip():
                errs.append(f"{f}: section_heading is needed for 'yes'")
    return errs


def get_paper_slots(form: dict[str, Any]) -> dict[str, str]:
    """Return the comparable slots of a paper profile."""
    out = {f: form[f] for f in ("received_date", "revised_date", "accepted_date", "published_date")}
    for f in USE_FIELDS:
        out[f] = form[f]["value"]
    out["tools"] = ",".join(sorted({re.sub(r"[^a-z0-9.]+", "", t["name"].lower()) for t in form["tools"]}))
    for f in DEGREE_FIELDS + LOCATION_FIELDS:
        out[f] = form[f]["value"]
    for f in ("ai_listed_as_author", "ai_generated_images", "supplement_referenced_not_in_text"):
        out[f] = form[f]
    return out


# ---------- running ----------

def get_items(kind: str, setters: list[str] | None) -> dict[str, str]:
    """Return {item_id: source text} for a kind, limited to the setters' venues when given."""
    venues = json.loads((DATA / "venues.json").read_text())
    if kind == "policy":
        sel = json.loads((LIB / "selections.json").read_text())
        keep = {v["venue_id"] for v in venues if setters is None or v["policy_setter"] in setters}
        ids = sorted({r["version_id"] for r in sel if r["venue_id"] in keep and r["version_id"] not in ("", "none")})
        return {i: (LIB / "versions" / f"{i}.txt").read_text() for i in ids}
    keys = sorted({k for v in venues if setters is None or v["policy_setter"] in setters for k in v["paper_keys"]})
    out = {}
    for k in keys:
        p = get_paper_path(k)
        if p is None:
            print(f"no text for {k}, skipped")
            continue
        out[k] = p.read_text()
    return out


def get_spec(kind: str) -> dict[str, Any]:
    """Return the per-kind instructions, models, check and slot functions."""
    if kind == "policy":
        return {"instructions": (AGENT / "POLICY_CODER.md").read_text(), "model": PolicyForm, "check_model": PolicyCheck,
                "errors": lambda f, i, s: get_policy_errors(f, i, s), "slots": get_policy_slots,
                "label": "version_id", "source_label": "Policy excerpt"}
    return {"instructions": (AGENT / "PAPER_CODER.md").read_text(), "model": PaperProfile, "check_model": PaperCheck,
            "errors": lambda f, i, s: get_paper_errors(f, i, s), "slots": get_paper_slots,
            "label": "paper_key", "source_label": "Paper text"}


def get_saved(path: Path) -> dict[str, Any] | None:
    """Return a saved CallResult, or None."""
    return json.loads(path.read_text()) if path.exists() else None


def set_results(client: Any, name: str, jobs: list[BatchJob], batch: bool,
                set_result: Callable[[BatchJob, CallResult], None]) -> None:
    """Run jobs through the Batch API or one call per job, handing each result to set_result as soon as it is
    known (per call, or when the batch rounds end). Side effects: API calls and whatever set_result does."""
    if batch:
        if jobs:
            results = get_batch_forms(client, name, jobs)
            for j in jobs:
                set_result(j, results[j.key])
        return

    def run(j: BatchJob) -> None:
        set_result(j, get_form(client, j.task, j.item_id, j.instructions, j.user_input, j.model_cls, j.check,
                               effort=j.effort))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(run, jobs))


def main(kind: str, setters: list[str] | None, only: str | None = None, batch: bool = False) -> None:
    spec = get_spec(kind)
    base = LIB / f"{kind}_codes"
    for d in ("coder1", "coder2", "checker", "final"):
        (base / d).mkdir(parents=True, exist_ok=True)
    items = get_items(kind, setters)
    client = get_client()
    print(f"{kind}: {len(items)} items", flush=True)

    def get_coder_job(item_id: str, coder: str) -> BatchJob:
        src = items[item_id]
        return BatchJob(key=f"{coder}/{item_id}", task=f"{kind}-{coder}", item_id=item_id,
                        instructions=spec["instructions"],
                        user_input=f"{spec['label']}: {item_id}\n\n{spec['source_label']}:\n\n{src}",
                        model_cls=spec["model"], check=lambda f: spec["errors"](f, item_id, src), effort="medium")

    if only in (None, "coder1", "coder2"):
        coders = [only] if only else ["coder1", "coder2"]
        todo = [(i, c) for i in items for c in coders
                if not ((base / c / f"{i}.json").exists() and get_saved(base / c / f"{i}.json")["accepted"])]  # type: ignore[index]

        def set_coded(job: BatchJob, res: CallResult) -> None:
            coder = job.task.split("-")[-1]
            (base / coder / f"{job.item_id}.json").write_text(json.dumps(res.model_dump(), indent=1))
            print(f"{kind} {coder} {job.item_id}: accepted={res.accepted} attempts={res.attempts} {res.seconds}s",
                  flush=True)
        set_results(client, f"{kind}-coders", [get_coder_job(i, c) for i, c in todo], batch, set_coded)
    if only not in (None, "checker"):
        return

    diffs: dict[str, list[dict[str, str]]] = {}
    for item_id in items:
        r1, r2 = get_saved(base / "coder1" / f"{item_id}.json"), get_saved(base / "coder2" / f"{item_id}.json")
        f1 = r1["form"] if r1 and r1["accepted"] else None
        f2 = r2["form"] if r2 and r2["accepted"] else None
        if f1 is None or f2 is None:
            diffs[item_id] = [{"slot": "whole form", "coder1": "accepted" if f1 else "not accepted",
                               "coder2": "accepted" if f2 else "not accepted"}]
            continue
        s1, s2 = spec["slots"](f1), spec["slots"](f2)
        diffs[item_id] = [{"slot": k, "coder1": s1.get(k, ""), "coder2": s2.get(k, "")}
                          for k in sorted(set(s1) | set(s2)) if s1.get(k) != s2.get(k)]
        if not diffs[item_id]:
            (base / "final" / f"{item_id}.json").write_text(json.dumps(f1, indent=1))
    (base / "differences.json").write_text(json.dumps(diffs, indent=1))
    instructions = (AGENT / "CHECKER.md").read_text() + "\n\n" + spec["instructions"]

    def get_checker_job(item_id: str) -> BatchJob:
        src = items[item_id]
        r1, r2 = get_saved(base / "coder1" / f"{item_id}.json"), get_saved(base / "coder2" / f"{item_id}.json")
        user = (f"{spec['label']}: {item_id}\n\nDifferences:\n{json.dumps(diffs[item_id], indent=1)}\n\n"
                f"Coder 1 form:\n{json.dumps(r1['form'] if r1 else None)}\n\n"
                f"Coder 2 form:\n{json.dumps(r2['form'] if r2 else None)}\n\n{spec['source_label']}:\n\n{src}")
        listed = {d["slot"] for d in diffs[item_id]}

        def errors(c: Any) -> list[str]:
            errs = spec["errors"](c.final, item_id, src)
            got = [r.slot for r in c.resolutions]
            missing = listed - set(got)
            if missing:
                errs.append(f"resolutions missing for slots {sorted(missing)}")
            dup = {s for s in got if got.count(s) > 1}
            if dup:
                errs.append(f"more than one resolution for slots {sorted(dup)}")
            return errs
        return BatchJob(key=item_id, task=f"{kind}-checker", item_id=item_id, instructions=instructions,
                        user_input=user, model_cls=spec["check_model"], check=errors, effort="high")

    todo = [i for i in items if diffs[i]]
    print(f"{kind}: {len(items) - len(todo)} agreed fully, {len(todo)} to the checker", flush=True)
    todo = [i for i in todo if not ((base / "checker" / f"{i}.json").exists()
                                    and get_saved(base / "checker" / f"{i}.json")["accepted"])]  # type: ignore[index]

    def set_checked(job: BatchJob, res: CallResult) -> None:
        (base / "checker" / f"{job.item_id}.json").write_text(json.dumps(res.model_dump(), indent=1))
        if res.accepted and res.form:
            (base / "final" / f"{job.item_id}.json").write_text(json.dumps(res.form["final"], indent=1))
        print(f"{kind} checker {job.item_id}: {len(diffs[job.item_id])} slots accepted={res.accepted} {res.seconds}s",
              flush=True)
    set_results(client, f"{kind}-checker", [get_checker_job(i) for i in todo], batch, set_checked)
    missing = [i for i in items if not (base / "final" / f"{i}.json").exists()]
    print(f"{kind}: final forms {len(items) - len(missing)}/{len(items)}; missing {missing}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    if only:
        args = [a for a in args if a != only]
    main(args[0], args[1].split(",") if len(args) > 1 else None, only, "--batch" in sys.argv)
