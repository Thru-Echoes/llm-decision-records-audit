"""Attach the agent harness's run figures to the subagent answers they belong to. No model calls.

Subagent (Claude) answers are written by the agents themselves; the harness reports each agent's run time, token use
and tool calls in completion notices. Notices can arrive before the answer is written, and early notices can quote
file sizes and counts that never existed, so a notice is matched to an answer only when the file size it quotes equals
the size of the answer on disk. Notices are logged one per line in the run folder's harness_notices.jsonl with the
fields agent, paper, stage, reported (text quoting the file size as "<n> bytes"), duration_ms, tokens and tool_uses.

For every answer with a matching notice, the meta file gets duration_ms_harness, subagent_tokens, tool_uses and
notice_matches_file; the count of earlier notices that did not match is recorded as notices_not_matching.
Exports: get_notices, get_matches, set_meta_from_notices.
Side effect: set_meta_from_notices rewrites the meta files it matches.
Run: python -m chapter1.machine_readable.harness <run_folder>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


def get_notices(run: Path) -> list[dict[str, Any]]:
    """Return the logged notices that name a paper and stage. Reads harness_notices.jsonl."""
    out = []
    for line in (run / "harness_notices.jsonl").read_text().splitlines():
        if line.strip():
            d = json.loads(line)
            if "paper" in d and "stage" in d:
                out.append(d)
    return out


def get_matches(run: Path, pipeline: str = "claude") -> dict[tuple[str, str], tuple[dict[str, Any] | None, int]]:
    """Return {(paper, stage): (the last notice whose quoted size equals the file on disk, or None; how many notices
    for that answer did not match)}. Reads the run folder."""
    out: dict[tuple[str, str], tuple[dict[str, Any] | None, int]] = {}
    notices = get_notices(run)
    for stage in ("pass", "review"):
        for f in sorted((run / pipeline / stage).glob("*.json")):
            if f.name.endswith(".meta.json"):
                continue
            paper, size = f.stem, f.stat().st_size
            mine = [n for n in notices if n["paper"] == paper and n["stage"] == stage]
            sizes = [re.findall(r"(\d[\d,]*) bytes", n.get("reported", "")) for n in mine]
            hit = [n for n, s in zip(mine, sizes) if s and int(s[0].replace(",", "")) == size]
            out[(paper, stage)] = (hit[-1] if hit else None, len(mine) - len(hit))
    return out


def set_meta_from_notices(run: Path, pipeline: str = "claude") -> list[str]:
    """Write the matching notice's figures into each answer's meta file; return one line per answer.
    Side effect: rewrites meta files."""
    lines = []
    for (paper, stage), (notice, misses) in sorted(get_matches(run, pipeline).items()):
        meta_p = run / pipeline / stage / f"{paper}.meta.json"
        meta: dict[str, Any] = json.loads(meta_p.read_text()) if meta_p.exists() else {"paper_key": paper, "task": stage}
        meta["notices_not_matching"] = misses
        if notice:
            meta.update({"duration_ms_harness": notice["duration_ms"], "subagent_tokens": notice["tokens"],
                         "tool_uses": notice["tool_uses"], "notice_matches_file": True})
        else:
            meta["notice_matches_file"] = False
        meta_p.write_text(json.dumps(meta, indent=1))
        lines.append(f"{stage} {paper}: {'matched' if notice else 'no matching notice'}; {misses} notices did not match")
    return lines


if __name__ == "__main__":
    print("\n".join(set_meta_from_notices(Path(sys.argv[1]))))
