"""One structured model call with validation feedback, shared by the discovery, policy and paper coders.

get_form sends instructions and one input to gpt-6.1-sol through the Responses API with a strict JSON-schema
output format built from a Pydantic model. It validates the parsed result with a caller-supplied check and,
when the check returns errors, sends the errors back in the same conversation for a corrected form, up to
MAX_ATTEMPTS. Every call is appended to data/library/calls.jsonl with its seconds and token counts.

get_batch_forms does the same for many items through the Batch API, at half the price, with results within
the batch completion window instead of seconds. Each round is one batch: every item still without an
accepted form is sent with its whole conversation so far (the batch does not keep server-side state), its
output is validated, and items with errors go into the next round with the errors appended, up to
MAX_ATTEMPTS rounds. The id of the open batch and the conversations are saved under data/library/batches/, so
an interrupted run resumes polling the same batch instead of paying for it again.

Exports: MODEL, get_client, get_form, get_batch_forms, BatchJob, CallResult.

Side effects: OpenAI API calls (including file uploads and batch creation), appends to
data/library/calls.jsonl, and writes the batch state files.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypeVar

from openai import OpenAI
from openai.lib._parsing._responses import type_to_text_format_param
from pydantic import BaseModel, ConfigDict, Field

from models import DATA
from run_passes import get_openai_client

MODEL = "gpt-6.1-sol"
MAX_ATTEMPTS = 3
CALL_LOG = DATA / "library" / "calls.jsonl"
BATCH_DIR = DATA / "library" / "batches"
POLL_SECONDS = 60
_lock = threading.Lock()
T = TypeVar("T", bound=BaseModel)


class CallResult(BaseModel):
    """The outcome of one get_form call."""

    form: dict[str, Any] | None = Field(..., description="The accepted form, or the last form when not accepted")
    accepted: bool = Field(..., description="The check returned no errors")
    errors: list[str] = Field(..., description="Errors of the last attempt")
    attempts: int = Field(..., description="Model calls made")
    seconds: float = Field(..., description="Wall time")
    usage: dict[str, int] = Field(..., description="input, cached_input, output, reasoning tokens")


def get_client() -> OpenAI:
    """Return an OpenAI client with a long timeout and no automatic retries."""
    return get_openai_client().with_options(timeout=1800, max_retries=0)


def set_call_log(row: dict[str, Any]) -> None:
    """Append one row to the call log. Side effect: writes data/library/calls.jsonl."""
    CALL_LOG.parent.mkdir(parents=True, exist_ok=True)
    with _lock, CALL_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def get_form(client: OpenAI, task: str, item_id: str, instructions: str, user_input: str, model_cls: type[T],
             check: Callable[[T], list[str]], effort: str = "medium",
             tools: list[dict[str, Any]] | None = None) -> CallResult:
    """Return a validated form for one item, retrying with the check's errors. Side effects: API calls, log row."""
    t0 = time.monotonic()
    usage = {"input": 0, "cached_input": 0, "output": 0, "reasoning": 0}
    items: list[Any] = [{"role": "user", "content": user_input}]
    prev: str | None = None
    form: dict[str, Any] | None = None
    errors: list[str] = ["no response"]
    attempt = 0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        resp = None
        for retry in range(4):
            try:
                kwargs: dict[str, Any] = {"model": MODEL, "instructions": instructions, "input": items,
                                          "text_format": model_cls, "reasoning": {"effort": effort},
                                          "max_output_tokens": 64000, "previous_response_id": prev}
                if tools:
                    kwargs["tools"] = tools
                resp = client.responses.parse(**kwargs)
                break
            except Exception as exc:  # noqa: BLE001  transient API errors are retried, then raised
                if retry == 3:
                    raise
                print(f"{task}/{item_id} api error {type(exc).__name__}: {str(exc)[:160]}; retrying", flush=True)
                time.sleep(20 * (retry + 1))
        assert resp is not None
        prev = resp.id
        if resp.usage:
            usage["input"] += resp.usage.input_tokens
            usage["cached_input"] += getattr(resp.usage.input_tokens_details, "cached_tokens", 0) or 0
            usage["output"] += resp.usage.output_tokens
            usage["reasoning"] += getattr(resp.usage.output_tokens_details, "reasoning_tokens", 0) or 0
        parsed = resp.output_parsed
        if parsed is None:
            errors = [f"no parsed output (status {resp.status})"]
            items = [{"role": "user", "content": "No form was returned. Return the complete form."}]
            continue
        form = parsed.model_dump()
        errors = check(parsed)
        if not errors:
            break
        items = [{"role": "user", "content": "The form has these problems. Return the complete corrected form.\n- "
                  + "\n- ".join(errors[:60])}]
    res = CallResult(form=form, accepted=not errors, errors=errors, attempts=attempt,
                     seconds=round(time.monotonic() - t0, 1), usage=usage)
    set_call_log({"task": task, "item": item_id, "accepted": res.accepted, "attempts": res.attempts,
                  "seconds": res.seconds, "usage": usage, "n_errors": len(errors), "model": MODEL,
                  "effort": effort, "at": datetime.now(UTC).isoformat()})
    return res


class BatchJob(BaseModel):
    """One item for get_batch_forms."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    key: str = Field(..., description="Unique id within the batch, such as 'coder1/v0123abcd'")
    task: str = Field(..., description="Task name for the call log, such as 'policy-coder1'")
    item_id: str = Field(..., description="Item id for the call log")
    instructions: str = Field(..., description="System instructions")
    user_input: str = Field(..., description="The first user message")
    model_cls: Any = Field(..., description="Pydantic model class of the output")
    check: Any = Field(..., description="Callable from a parsed model to a list of error strings")
    effort: str = Field(default="medium", description="Reasoning effort")


def get_batch_line(job: BatchJob, conversation: list[dict[str, Any]]) -> dict[str, Any]:
    """Return one Batch API request line for a job and its conversation so far."""
    return {"custom_id": job.key, "method": "POST", "url": "/v1/responses",
            "body": {"model": MODEL, "instructions": job.instructions, "input": conversation,
                     "reasoning": {"effort": job.effort}, "max_output_tokens": 64000,
                     "text": {"format": type_to_text_format_param(job.model_cls)}}}


def get_output_text(body: dict[str, Any]) -> str | None:
    """Return the output text of a Responses API body, or None."""
    for item in body.get("output") or []:
        if item.get("type") == "message":
            for part in item.get("content") or []:
                if part.get("type") == "output_text":
                    return part.get("text")
    return None


def get_usage(body: dict[str, Any]) -> dict[str, int]:
    """Return input, cached_input, output and reasoning token counts of a Responses API body."""
    u = body.get("usage") or {}
    return {"input": u.get("input_tokens", 0) or 0,
            "cached_input": (u.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0,
            "output": u.get("output_tokens", 0) or 0,
            "reasoning": (u.get("output_tokens_details") or {}).get("reasoning_tokens", 0) or 0}


def get_round_results(client: OpenAI, batch: Any) -> dict[str, tuple[dict[str, Any] | None, str]]:
    """Return {custom_id: (response body or None, error text)} for a finished batch."""
    out: dict[str, tuple[dict[str, Any] | None, str]] = {}
    for file_id, is_error in ((batch.output_file_id, False), (batch.error_file_id, True)):
        if not file_id:
            continue
        for line in client.files.content(file_id).text.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            resp = row.get("response") or {}
            if is_error or row.get("error") or resp.get("status_code") != 200:
                out[row["custom_id"]] = (None, json.dumps(row.get("error") or resp.get("body"))[:300])
            else:
                out[row["custom_id"]] = (resp["body"], "")
    return out


def get_finished_batch(client: OpenAI, batch_id: str, label: str) -> Any:
    """Poll a batch until it ends and return it. Raises when it ends without an output (failed, expired with
    nothing done, cancelled). Side effects: API polling, progress lines on stdout."""
    last = ""
    while True:
        batch = client.batches.retrieve(batch_id)
        counts = batch.request_counts
        line = f"{label}: batch {batch_id} {batch.status} " + (
            f"{counts.completed}/{counts.total} done, {counts.failed} failed" if counts else "")
        if line != last:
            print(line, flush=True)
            last = line
        if batch.status in ("completed", "expired", "cancelled", "failed"):
            if batch.status == "failed" or not (batch.output_file_id or batch.error_file_id):
                raise RuntimeError(f"batch {batch_id} ended {batch.status} with no results: {batch.errors}")
            return batch
        time.sleep(POLL_SECONDS)


def get_batch_forms(client: OpenAI, name: str, jobs: list[BatchJob]) -> dict[str, CallResult]:
    """Return {job key: CallResult} for jobs run through the Batch API, with validation feedback rounds.

    name labels the state file data/library/batches/<name>.json, which holds the open batch id, the round and
    every job's conversation and usage, so rerunning with the same name and jobs resumes instead of resubmitting.
    When all rounds end, the state file is renamed <name>.done.json.

    Side effects: file uploads, batch creation and polling, state file writes, one call-log row per job.
    """
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    path = BATCH_DIR / f"{name}.json"
    by_key = {j.key: j for j in jobs}
    state: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {}
    if set(state.get("keys", [])) != set(by_key):
        state = {"keys": sorted(by_key), "round": 0, "batch_id": "", "started": time.time(),
                 "conv": {k: [{"role": "user", "content": j.user_input}] for k, j in by_key.items()},
                 "usage": {k: {"input": 0, "cached_input": 0, "output": 0, "reasoning": 0} for k in by_key},
                 "forms": {}, "errors": {k: ["no response"] for k in by_key}, "done": [],
                 "attempts": {k: 0 for k in by_key}}
    pending = [k for k in state["keys"] if k not in state["done"]]
    while pending and (state["batch_id"] or state["round"] < MAX_ATTEMPTS):
        if not state["batch_id"]:
            state["round"] += 1
            body = "\n".join(json.dumps(get_batch_line(by_key[k], state["conv"][k])) for k in pending)
            up = client.files.create(file=(f"{name}_r{state['round']}.jsonl", body.encode()), purpose="batch")
            batch = client.batches.create(input_file_id=up.id, endpoint="/v1/responses", completion_window="24h",
                                          metadata={"name": name, "round": str(state["round"])})
            state["batch_id"] = batch.id
            for k in pending:
                state["attempts"][k] += 1
            path.write_text(json.dumps(state))
            print(f"{name}: round {state['round']} submitted {len(pending)} requests as {batch.id}", flush=True)
        results = get_round_results(client, get_finished_batch(client, state["batch_id"], name))
        for k in pending:
            job, (resp_body, err) = by_key[k], results.get(k, (None, "no result in batch output"))
            if resp_body is None:
                state["errors"][k] = [f"batch request failed: {err}"]
                continue
            for f, n in get_usage(resp_body).items():
                state["usage"][k][f] += n
            text = get_output_text(resp_body)
            try:
                parsed = job.model_cls.model_validate_json(text or "")
            except Exception as exc:  # noqa: BLE001  an unparsable form is fed back like a validation error
                state["errors"][k] = [f"no parsed output ({type(exc).__name__})"]
                state["conv"][k] += [{"role": "assistant", "content": text or ""},
                                     {"role": "user", "content": "No valid form was returned. Return the complete form."}]
                continue
            state["forms"][k] = parsed.model_dump()
            state["errors"][k] = job.check(parsed)
            if not state["errors"][k]:
                state["done"].append(k)
            else:
                state["conv"][k] += [{"role": "assistant", "content": text},
                                     {"role": "user", "content": "The form has these problems. Return the complete "
                                      "corrected form.\n- " + "\n- ".join(state["errors"][k][:60])}]
        state["batch_id"] = ""
        path.write_text(json.dumps(state))
        pending = [k for k in state["keys"] if k not in state["done"]]
    seconds = round(time.time() - state["started"], 1)
    out: dict[str, CallResult] = {}
    for k, job in by_key.items():
        errs = [] if k in state["done"] else state["errors"][k]
        res = CallResult(form=state["forms"].get(k), accepted=not errs, errors=errs,
                         attempts=state["attempts"][k],
                         seconds=seconds, usage=state["usage"][k])
        out[k] = res
        set_call_log({"task": job.task, "item": job.item_id, "accepted": res.accepted, "attempts": res.attempts,
                      "seconds": seconds, "usage": res.usage, "n_errors": len(errs), "model": MODEL,
                      "effort": job.effort, "batch": True, "at": datetime.now(UTC).isoformat()})
    path.replace(path.with_suffix(".done.json"))  # kept as the record of the rounds; a new run starts fresh
    return out
