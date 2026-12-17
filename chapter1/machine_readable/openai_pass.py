"""Run a reading pass or a review on one paper's packet with an OpenAI model, and save everything about the call.

The model gets the shared instructions (instructions/<task>_v<N>.md) as the system message, the packet text
(packet_v<N>.md) and every packet image (images_v<N>.json, with its label) as the user message, and must answer in the shared format (schema.py)
through strict structured output. For a review, the reading pass under review is added to the user message.

Saved per call, under the run folder given: <paper>.json (the parsed answer), <paper>.meta.json (model, start and
end time, seconds, token use, estimated cost, finish reason, packet and instruction checksums, attempt count) and
<paper>.raw.json (the full API response). The key is read from the repository's .env file and never printed.

Prices are third-party listings (OpenAI's page could not be read on 2026-11-15), per million tokens; the cost is an
estimate from them and the reported token counts.

Exports: PRICES, get_key, get_messages, set_call, main.
Side effects: set_call calls the OpenAI API (cost) and writes the three files.
An existing answer is never overwritten: a call whose answer file exists stops with an error, so a rerun goes to a
new run folder.
Run: python -m chapter1.machine_readable.openai_pass pass gpt-6.1-terra <run_folder> PW13 P036 --version 2
     python -m chapter1.machine_readable.openai_pass review gpt-6.1-terra <run_folder> PW13 ... --of <pass_folder> --version 2
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chapter1.machine_readable.schema import (Findings, FindingsV2, FindingsV3, FindingsV4, Review, ReviewV2, ReviewV3,
                                              ReviewV4, get_strict_schema)
from chapter1.paths import BUNDLES, PACKAGE

INSTRUCTIONS = Path(__file__).resolve().parent / "instructions"
ENV = PACKAGE / ".env"
PRICES = {"gpt-6-luna": (0.10, 0.50), "gpt-6.1-terra": (1.00, 5.00), "gpt-6.1-sol": (2.00, 10.00)}  # $ per M in, out
# gpt-6.1-terra is listed by one tracker only; treat its estimate as the least certain


def get_key() -> str:
    """Return the OpenAI key from the repository's .env file. Reads the file; never prints the key."""
    for line in ENV.read_text().splitlines():
        m = re.match(r"\s*OPENAI_API_KEY\s*=\s*(.+)", line)
        if m:
            return m.group(1).strip().strip("'\"")
    raise RuntimeError(f"OPENAI_API_KEY not found in {ENV}")


# Bytes of image files per request. The API refuses more than 50 MB of images in total, and counts about twice the
# file bytes (B2-025: 29.9 MB of files was counted as 60.5 MB), so above 20 MB of files the pictures go as JPEG at
# quality 70 (B2-025: 18.6 MB, about 38 MB as the API counts).
IMAGE_LIMIT = 20_000_000


def get_image_payload(path: Path, as_jpeg: bool) -> tuple[str, bytes]:
    """Return (mime type, bytes) for one picture: the file as it is, or re-encoded as JPEG (quality 70, same pixel
    size) when as_jpeg is set and the file is not already JPEG. Reads the file."""
    if as_jpeg and not path.name.lower().endswith((".jpg", ".jpeg")):
        import fitz  # pymupdf
        return "image/jpeg", fitz.Pixmap(str(path)).tobytes("jpeg", jpg_quality=70)
    return ("image/png" if path.name.lower().endswith(".png") else "image/jpeg"), path.read_bytes()


def get_needs_jpeg(paper_key: str, packet_version: int) -> bool:
    """Return whether a paper's pictures exceed IMAGE_LIMIT as files, so they are sent re-encoded as JPEG. Reads the
    image list."""
    root = BUNDLES / paper_key
    imgs = json.loads((root / f"images_v{packet_version}.json").read_text())
    return sum((root / i["path"]).stat().st_size for i in imgs) > IMAGE_LIMIT


def get_messages(task: str, paper_key: str, under_review: str = "", version: int = 1,
                 packet_version: int | None = None) -> list[dict[str, Any]]:
    """Return the chat messages for one call: instructions, packet text, labelled images, and the pass under review.
    Pictures are re-encoded as JPEG only when their files exceed IMAGE_LIMIT (get_needs_jpeg). Reads the packet
    files."""
    root = BUNDLES / paper_key
    pv = packet_version or version
    name = "" if pv == 1 and (root / "packet.md").exists() else f"_v{pv}"
    as_jpeg = name != "" and get_needs_jpeg(paper_key, pv)
    content: list[dict[str, Any]] = [{"type": "text", "text": (root / f"packet{name}.md").read_text()}]
    for img in json.loads((root / f"images{name}.json").read_text()):
        mime, raw = get_image_payload(root / img["path"], as_jpeg)
        data = base64.b64encode(raw).decode()
        content += [{"type": "text", "text": f"Picture: {img['label']}"},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}]
    if under_review:
        content.append({"type": "text", "text": "The reading pass to review:\n" + under_review})
    return [{"role": "system", "content": (INSTRUCTIONS / f"{task}_v{version}.md").read_text()},
            {"role": "user", "content": content}]


def set_call(task: str, model: str, run: Path, paper_key: str, of: Path | None = None,
             version: int = 1, packet_version: int | None = None) -> dict[str, Any]:
    """Run one call and save its answer, metadata and raw response; return the metadata.
    Side effects: calls the OpenAI API and writes three files under run."""
    from openai import OpenAI
    client = OpenAI(api_key=get_key())
    if (run / f"{paper_key}.json").exists() or (run / f"{paper_key}.meta.json").exists():
        raise FileExistsError(f"{run / paper_key}.json exists; answers are never overwritten, use a new run folder")
    fmt = {1: (Findings, Review), 2: (FindingsV2, ReviewV2), 3: (FindingsV3, ReviewV3),
           4: (FindingsV4, ReviewV4)}[version][task == "review"]
    under = (of / f"{paper_key}.json").read_text() if of else ""
    pv = packet_version or version
    messages = get_messages(task, paper_key, under, version, pv)
    schema = {"type": "json_schema", "json_schema": {"name": fmt.__name__, "strict": True,
                                                     "schema": get_strict_schema(fmt)}}
    run.mkdir(parents=True, exist_ok=True)
    started, t0, attempts, resp, parsed, error = datetime.now(UTC), time.monotonic(), 0, None, None, ""
    for budget in (32000, 64000):
        attempts += 1
        resp = client.chat.completions.create(model=model, messages=messages, response_format=schema,  # type: ignore[arg-type]
                                              max_completion_tokens=budget)
        text = resp.choices[0].message.content or ""
        try:
            parsed = fmt.model_validate_json(text)
            break
        except Exception as exc:
            error = f"{type(exc).__name__}: {str(exc)[:300]}"
    seconds = round(time.monotonic() - t0, 1)
    assert resp is not None
    u = resp.usage
    tin, tout = (u.prompt_tokens, u.completion_tokens) if u else (0, 0)
    reasoning = getattr(getattr(u, "completion_tokens_details", None), "reasoning_tokens", 0) if u else 0
    pin, pout = PRICES.get(model, (0.0, 0.0))
    meta = {"paper_key": paper_key, "task": task, "model": model, "started": started.isoformat(timespec="seconds"),
            "seconds": seconds, "attempts": attempts, "finish_reason": resp.choices[0].finish_reason,
            "input_tokens": tin, "output_tokens": tout, "reasoning_tokens": reasoning,
            "cost_usd_estimate": round(tin / 1e6 * pin + tout / 1e6 * pout, 4),
            "version": version, "packet_version": pv,
            "packet_sha256": (BUNDLES / paper_key / f"packet_v{pv}.sha256").read_text().strip(),
            "instructions_sha256": hashlib.sha256((INSTRUCTIONS / f"{task}_v{version}.md").read_bytes()).hexdigest(),
            "valid": parsed is not None, "error": "" if parsed else error,
            "images_sent_as_jpeg": pv > 1 and get_needs_jpeg(paper_key, pv)}
    stem = get_claimed_stem(run, paper_key)  # claimed at write time, so two runs can never replace each other
    meta["saved_as"] = stem
    (run / f"{stem}.raw.json").write_text(resp.model_dump_json(indent=1))
    (run / f"{stem}.meta.json").write_text(json.dumps(meta, indent=1))
    if parsed:
        (run / f"{stem}.json").write_text(parsed.model_dump_json(indent=1))
    return meta


def get_claimed_stem(run: Path, paper_key: str) -> str:
    """Return the file stem this call may write: the paper key if its claim file can be created exclusively, else a
    numbered duplicate stem. Side effect: creates the claim file <stem>.claim."""
    import os
    for n in range(0, 100):
        stem = paper_key if n == 0 else f"{paper_key}.duplicate{n}"
        try:
            os.close(os.open(run / f"{stem}.claim", os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return stem
        except FileExistsError:
            continue
    raise RuntimeError(f"no free file name for {paper_key} in {run}")


def main() -> None:
    """Run the task for each paper named. Side effects: as set_call."""
    args = sys.argv[1:]
    opts = {a: args[i + 1] for i, a in enumerate(args) if a in ("--of", "--version", "--packet")}
    pos = [a for i, a in enumerate(args) if a not in opts and (i == 0 or args[i - 1] not in opts)]
    task, model, run, *papers = pos
    of, version = (Path(opts["--of"]) if "--of" in opts else None), int(opts.get("--version", "1"))
    packet_version = int(opts["--packet"]) if "--packet" in opts else None
    failed = []
    for p in papers:
        if task == "review" and of and not (of / f"{p}.json").exists():
            failed.append(p)
            print(f"{p}: SKIPPED, no pass answer in {of}", flush=True)
            continue
        try:
            m = set_call(task, model, Path(run), p, of, version, packet_version)
        except Exception as exc:  # an API error on one paper is reported and the rest continue; the exit code shows it
            failed.append(p)
            print(f"{p}: FAILED {type(exc).__name__}: {str(exc)[:300]}", flush=True)
            continue
        print(f"{p}: {m['model']} {m['task']} {m['seconds']} s, in {m['input_tokens']:,} out {m['output_tokens']:,} "
              f"(reasoning {m['reasoning_tokens']:,}), ~${m['cost_usd_estimate']}, valid {m['valid']} {m['error']}",
              flush=True)
    if failed:
        print(f"failed: {' '.join(failed)}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
