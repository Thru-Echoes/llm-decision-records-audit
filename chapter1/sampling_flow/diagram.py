"""Flow diagram of the paper-audit search and sampling, drawn from `get_flow_counts()` with Graphviz.

`get_dot(counts)` is pure: it returns the diagram as DOT text. `main()` has side effects: it writes
data/sampling_flow/{sampling_flow.dot,.svg,.png,.pdf} and counts.json under this package, and runs the Graphviz `dot`
program. Run it with `python -m chapter1.sampling_flow.diagram`.

Exports: `get_n`, `get_dot`, `main`.
"""

from __future__ import annotations

import shutil
import subprocess

from chapter1.paths import DATA
from chapter1.sampling_flow.counts import FlowCounts, get_flow_counts

OUT = DATA / "sampling_flow"


def get_n(n: int) -> str:
    """Format a count with a thousands separator. Input: an int. Output: a string such as '6,733'."""
    return f"{n:,}"


def get_removed_label(c: FlowCounts) -> str:
    """Label of the full-text exclusion box: the total, then each reason with its count when recorded, else the
    reasons alone. Input: FlowCounts. Output: DOT label text."""
    d = c.draw
    if d.excluded_by_reason:
        lines = "".join(f"  {k}: {v}\\l" for k, v in d.excluded_by_reason.items())
    else:
        lines = "".join(f"  {k}\\l" for k in d.exclusion_criteria)
    return f"Removed after full-text reading: {d.sampled - d.final}\\l{lines}"


def get_dot(c: FlowCounts) -> str:
    """Build the flow diagram as DOT text. Input: FlowCounts. Output: a DOT digraph string. Pure."""
    d = c.draw
    side = 'style="", width=3.0'
    return f"""digraph sampling_flow {{
  graph [rankdir=TB, nodesep=0.4, ranksep=0.35, fontname="Arial", splines=ortho, newrank=true];
  node [shape=box, style="rounded", fontname="Arial", fontsize=11, margin="0.16,0.08", width=3.2];
  edge [arrowsize=0.6, color="#444444"];

  ident [label="Records identified (19 March 2026)\\nWeb of Science {get_n(c.wos_q1)}, Scopus {get_n(c.scopus_q2 + c.scopus_q2_supp)}\\nn = {get_n(c.identified)}"];
  dup [label="Duplicates removed: {get_n(c.duplicates)}\\l", {side}];
  uniq [label="Unique records\\nn = {get_n(c.unique)}"];
  scx [label="Excluded: {get_n(c.prescore_excluded + c.screen_excluded)}\\l  keyword pre-scoring: {get_n(c.prescore_excluded)}\\l  AI-assisted title and abstract\\l  screening: {get_n(c.screen_excluded)}\\l", {side}];
  pool [label="Passed title and abstract screening\\nn = {get_n(c.screened_in)}"];
  samp [label="Random sample\\nn = {get_n(d.sampled)}"];
  rem [label="{get_removed_label(c)}", {side}];
  fin [label="Final sample\\nn = {get_n(d.final)} papers ({d.years})", penwidth=2];

  ident -> uniq; ident -> dup [constraint=false];
  uniq -> pool; uniq -> scx [constraint=false];
  pool -> samp;
  samp -> fin; samp -> rem [constraint=false];

  {{ rank=same; ident; dup; }}
  {{ rank=same; uniq; scx; }}
  {{ rank=same; samp; rem; }}
}}
"""


def main() -> None:
    """Write the counts and the diagram. Side effects: creates data/sampling_flow/, writes counts.json and
    sampling_flow.{dot,svg,png,pdf}, and runs Graphviz `dot`. Raises if `dot` is not installed."""
    dot_bin = shutil.which("dot")
    if dot_bin is None:
        raise RuntimeError("Graphviz `dot` is required to draw the diagram")
    counts = get_flow_counts()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "counts.json").write_text(counts.model_dump_json(indent=2) + "\n")
    dot_path = OUT / "sampling_flow.dot"
    dot_path.write_text(get_dot(counts))
    for fmt, extra in (("svg", []), ("pdf", []), ("png", ["-Gdpi=300"])):
        subprocess.run([dot_bin, f"-T{fmt}", *extra, str(dot_path), "-o", str(OUT / f"sampling_flow.{fmt}")],
                       check=True)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
