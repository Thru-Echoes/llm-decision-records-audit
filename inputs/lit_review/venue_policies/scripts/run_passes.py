"""Run the two independent extraction passes over every saved policy text.

Pass A is Claude Opus 5.5 through a headless, isolated `claude -p` call (empty working directory, a one-line
system prompt, no setting sources, no MCP servers, no tools), so it sees nothing but the prompt. Pass B is
the OpenAI model named on the command line through chat completions. Both receive the identical prompt built
by get_prompt(): the venue, the page URL, the archive timestamp, and the full saved text. Neither pass sees
the other, any coder score, or any expected answer.

Side effects: one subprocess or API call per text and pass, run concurrently; writes one JSON record per call
to passes/<A|B>/<snapshot-stem>.json (prompt, raw response, parsed fields or the validation error, finish
reason, token counts, wall time). Existing records are kept, so a rerun only fills gaps. Reads
OPENAI_API_KEY from the environment or a local .env without printing it.

Run: python3 run_passes.py pilot gpt-6.1-sol
"""

from __future__ import annotations

import hashlib
import os
import json
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI
from pydantic import ValidationError

from models import DATA, PASSES, ROOT, VenueYearFields

CLAUDE_MODEL = "claude-opus-5-5"
SYSTEM = "You read documents and report exactly what they say, as JSON."
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"  # optional; the OPENAI_API_KEY environment variable is read first

FIELD_GUIDE = """Return one JSON object with exactly these keys:
- has_genai_author_policy: "yes" if the text contains a policy on authors' use of generative AI or large language
  models, "no" if it does not, "no text obtained" if the text is not a readable policy page.
- passages: list of every passage on generative AI or AI-assisted tools, each copied character for character from
  the text (no paraphrase, no added or removed words, no ellipses inside a passage), at most about 150 words each.
  Split a longer section into several passages.
- passage_locations: list, same length as passages, naming the heading or part of the page each passage is under.
- disclosure: "required", "recommended", or "not mentioned" (disclosure of AI use by authors).
- disclose_tool_name, disclose_tool_version, disclose_purpose, disclose_prompts: each "yes" if the text asks
  authors to disclose that item, "no" if it says it need not be disclosed, "not mentioned" otherwise.
  disclose_purpose means the purpose of use or how the tool was used.
- disclose_other: anything else the text asks authors to disclose about AI use, in the text's words, or "".
- location_methods, location_acknowledgments, location_cover_letter, location_declaration: each "yes" if the
  text names that place for the disclosure (location_declaration means a dedicated statement or declaration
  section), "no" if it excludes it, "not mentioned" otherwise.
- location_other: any other place named, in the text's words, or "".
- scope: "writing and editing only", "any use in the research", "specific uses named", or "unspecified",
  describing which uses of AI the disclosure or policy covers.
- restrict_ai_author, restrict_ai_images, restrict_peer_review: each "yes" if the text restricts that (AI listed
  as an author, AI-generated images, AI use in peer review), "no" if it explicitly allows it, else "not mentioned".
- restrict_other: any other restriction on AI use, in the text's words, or "".
- stated_effective_date: an effective, published or last-updated date the page prints for its AI policy, copied
  as printed, or "".
Describe only what the text says. Do not judge whether the policy is adequate. Do not use outside knowledge of
this publisher. Return only the JSON object."""


def get_prompt(venue_name: str, url: str, archive: str, timestamp: str, text: str) -> str:
    """Return the prompt both passes receive for one saved policy text."""
    return (f"Below is the text of a web page saved by the {archive} web archive at timestamp {timestamp} "
            f"(YYYYMMDDhhmmss). The page is {url}. It is one of the pages that may state the policy of the "
            f"publication venue \"{venue_name}\" for authors. Determine what this page, as saved on that date, "
            f"says authors must or may do about the use of generative AI or large language models.\n\n"
            f"{FIELD_GUIDE}\n\n----- PAGE TEXT -----\n{text}\n----- END PAGE TEXT -----")


def get_parsed(raw: str) -> tuple[dict | None, str]:
    """Return (validated fields as dict, error string) from a model's raw reply."""
    body = raw.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        return VenueYearFields.model_validate(json.loads(body)).model_dump(), ""
    except (json.JSONDecodeError, ValidationError) as exc:
        return None, f"{type(exc).__name__}: {str(exc)[:500]}"


def get_pass_a(prompt: str) -> dict:
    """Run pass A through an isolated headless Claude call and return the call record."""
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as empty:
        proc = subprocess.run(
            ["claude", "-p", "--output-format", "json", "--model", CLAUDE_MODEL, "--tools", "",
             "--no-session-persistence", "--system-prompt", SYSTEM, "--setting-sources", "",
             "--strict-mcp-config", "--exclude-dynamic-system-prompt-sections"],
            input=prompt, capture_output=True, text=True, cwd=empty, timeout=1800)
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"raw": proc.stdout[-2000:], "stderr": proc.stderr[-2000:], "finish_reason": "subprocess error",
                "seconds": round(time.monotonic() - t0, 1)}
    usage = out.get("usage", {})
    return {"raw": out.get("result", ""), "finish_reason": out.get("stop_reason", ""),
            "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
            + usage.get("cache_read_input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "reasoning_tokens": usage.get("output_tokens_details", {}).get("thinking_tokens", 0),
            "cost_usd": out.get("total_cost_usd", 0.0), "seconds": round(time.monotonic() - t0, 1)}


def get_openai_client() -> OpenAI:
    """Return an OpenAI client keyed from OPENAI_API_KEY in the environment, else from ENV_FILE. The key is never
    printed."""
    if os.environ.get("OPENAI_API_KEY"):
        return OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    for line in (ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []):
        if line.startswith("OPENAI_API_KEY="):
            return OpenAI(api_key=line.split("=", 1)[1].strip().strip('"').strip("'"))
    raise RuntimeError("OPENAI_API_KEY not set and not found in ENV_FILE")


def get_pass_b(client: OpenAI, model: str, prompt: str) -> dict:
    """Run pass B through chat completions, retrying once on empty content with a larger budget."""
    t0 = time.monotonic()
    record: dict = {}
    for budget in (24000, 64000):
        resp = client.chat.completions.create(
            model=model, max_completion_tokens=budget,
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}])
        choice, usage = resp.choices[0], resp.usage
        details = getattr(usage, "completion_tokens_details", None)
        record = {"raw": choice.message.content or "", "finish_reason": choice.finish_reason,
                  "input_tokens": usage.prompt_tokens if usage else 0,
                  "output_tokens": usage.completion_tokens if usage else 0,
                  "reasoning_tokens": getattr(details, "reasoning_tokens", 0) if details else 0,
                  "model_returned": resp.model, "budget": budget}
        if record["raw"].strip():
            break
    record["seconds"] = round(time.monotonic() - t0, 1)
    return record


def set_call(pass_id: str, item: dict, model: str, client: OpenAI | None) -> str:
    """Run one pass on one text and write its record. Side effect: writes passes/<pass_id>/<stem>.json."""
    out = PASSES / pass_id / f"{Path(item['text_path']).stem}__{item['venue_id']}.json"
    text = (ROOT / item["text_path"]).read_text().split("\n\n", 1)[1]
    prompt = get_prompt(item["venue_name"], item["url"], item["archive"], item["timestamp"], text)
    prompt_sha = hashlib.sha256(prompt.encode()).hexdigest()
    if out.exists():
        old = json.loads(out.read_text())
        if old.get("fields") and old.get("prompt_sha256") == prompt_sha:
            return f"{pass_id} cached {out.name}"
    attempts = []
    for _ in range(2):
        record = get_pass_a(prompt) if pass_id == "A" else get_pass_b(client, model, prompt)  # type: ignore[arg-type]
        fields, error = get_parsed(record["raw"])
        attempts.append({"finish_reason": record["finish_reason"], "validation_error": error})
        if fields:
            break
    record.update({"pass_id": pass_id, "model": CLAUDE_MODEL if pass_id == "A" else model, **item,
                   "prompt": prompt, "prompt_sha256": prompt_sha, "fields": fields, "validation_error": error,
                   "attempts": attempts})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=1))
    return f"{pass_id} {record['finish_reason']} {record['seconds']}s err={bool(error)} {out.name[:60]}"


def main(tag: str, model: str) -> None:
    venues = {v["venue_id"]: v for v in json.loads((DATA / "venues.json").read_text())}
    snaps = json.loads((DATA / f"snapshots_{tag}.json").read_text())
    items = [{**s, "venue_name": venues[s["venue_id"]]["venue_name"]} for s in snaps]
    client = get_openai_client()
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(set_call, p, it, model, client) for it in items for p in ("A", "B")]
        for fut in futures:
            try:
                print(fut.result(), flush=True)
            except Exception as exc:  # noqa: BLE001  report and keep going so one failure does not stop the run
                print(f"call failed: {type(exc).__name__}: {exc}", flush=True)
    print(f"done in {time.monotonic() - t0:.0f}s, {len(futures)} calls")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
