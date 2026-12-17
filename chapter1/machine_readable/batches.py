"""Draw the machine-readability batches reproducibly. No model calls.

The 92 chapter papers (B2-002 excluded) minus the seven pilot papers are shuffled with a fixed seed. The first
BATCH1_SIZE form batch 1, read by the cheaper OpenAI model (gpt-6-luna, pass and review), as decided after the third
pilot. The rest are split alternately into a Claude half (Sonnet pass, Opus review) and an OpenAI half, so neither
half is chosen by hand. The plan is written to data/machine_readable/batches.json with the seed, so it can be rebuilt.

The full version-4 run (decided 2026-11-15) reads every chapter paper with instructions version 4: the three papers
of the version-4 check (CHECK_V4) by both pipelines, and every other paper by one of them. The 75 not yet read keep
the Claude and OpenAI halves above; the 14 papers read earlier with older instructions are split alternately after
the same seeded shuffle. get_full_plan returns it; set_full_plan writes full_v4_plan.json.

Exports: PILOT, SEED, CHECK_V4, get_plan, set_plan, get_full_plan, set_full_plan, get_progress.
Side effects: set_plan writes batches.json; set_full_plan writes full_v4_plan.json.
Run: python -m chapter1.machine_readable.batches [progress]
"""

from __future__ import annotations

import json
import random
from typing import Any

from chapter1.machine_readable.bundle import get_papers
from chapter1.paths import EXCLUDED, MR_DATA

PILOT = ("PW13", "P036", "B2-066", "B2-001", "B2-061", "PW08", "P024")
SEED = 20261115
BATCH1_SIZE = 10


def get_plan() -> dict[str, Any]:
    """Return the batch plan: pilot papers, batch 1, and the Claude and OpenAI halves of the rest. Reads the paper
    list only."""
    rest = sorted(k for k in get_papers() if k not in EXCLUDED and k not in PILOT)
    random.Random(SEED).shuffle(rest)
    batch1, remaining = rest[:BATCH1_SIZE], rest[BATCH1_SIZE:]
    return {"seed": SEED, "pilot": list(PILOT), "batch1_luna": batch1,
            "remaining_claude": remaining[0::2], "remaining_openai": remaining[1::2],
            "counts": {"chapter_papers": len(rest) + len(PILOT), "pilot": len(PILOT), "batch1": len(batch1),
                       "remaining_claude": len(remaining[0::2]), "remaining_openai": len(remaining[1::2])}}


def set_plan() -> dict[str, Any]:
    """Write batches.json and return the plan. Side effect: writes the file (an existing plan is never replaced)."""
    path = MR_DATA / "batches.json"
    plan = get_plan()
    if path.exists():
        saved = json.loads(path.read_text())
        if saved != plan:
            raise RuntimeError("batches.json exists and differs from the plan the code draws now; keep the saved plan")
        return saved
    path.write_text(json.dumps(plan, indent=1))
    return plan


CHECK_V4 = ("PW13", "B2-061", "B2-058")


def get_full_plan() -> dict[str, Any]:
    """Return the version-4 run plan: the check papers, and the Claude and OpenAI lists. Reads the saved batch plan."""
    plan = json.loads((MR_DATA / "batches.json").read_text())
    earlier = sorted(k for k in plan["pilot"] + plan["batch1_luna"] if k not in CHECK_V4)
    random.Random(SEED).shuffle(earlier)
    claude = sorted(plan["remaining_claude"] + earlier[0::2])
    openai = sorted(plan["remaining_openai"] + earlier[1::2])
    return {"seed": SEED, "check_v4_both": list(CHECK_V4), "claude": claude, "openai": openai,
            "counts": {"check": len(CHECK_V4), "claude": len(claude), "openai": len(openai),
                       "total": len(CHECK_V4) + len(claude) + len(openai)}}


def set_full_plan() -> dict[str, Any]:
    """Write full_v4_plan.json (never replacing a different saved plan) and return it. Side effect: writes the file."""
    path = MR_DATA / "full_v4_plan.json"
    plan = get_full_plan()
    if path.exists() and json.loads(path.read_text()) != plan:
        raise RuntimeError("full_v4_plan.json exists and differs from the plan the code draws now; keep the saved plan")
    path.write_text(json.dumps(plan, indent=1))
    return plan


def get_progress(run_name: str = "full_v4_2026-11-15") -> dict[str, dict[str, list[str]]]:
    """Return, per pipeline and stage, the papers of the full plan still without an answer file. Reads the run folder."""
    plan = json.loads((MR_DATA / "full_v4_plan.json").read_text())
    run = MR_DATA / run_name
    out: dict[str, dict[str, list[str]]] = {}
    for pipe, papers in (("claude", plan["claude"]), ("terra", plan["openai"])):
        out[pipe] = {st: [k for k in papers if not (run / pipe / st / f"{k}.json").exists()] for st in ("pass", "review")}
    return out


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["progress"]:
        for pipe, stages in get_progress().items():
            print(pipe, {st: f"{len(v)} missing" for st, v in stages.items()})
    else:
        plan = set_plan()
        print(json.dumps(plan["counts"]), "\nbatch 1:", " ".join(plan["batch1_luna"]))
        full = set_full_plan()
        print("full v4:", json.dumps(full["counts"]))
