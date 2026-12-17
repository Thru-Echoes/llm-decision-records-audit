"""Chapter 1 rubric figures from the combined human scores: Figure 2 (the seven questions) and Figure 3 (every
variable).

Scores are 0 (absent), 1 (partial) or 2 (complete) per paper and variable, shown divided by 2. A paper's
dimension score is the mean of its scored variables in that dimension, divided by 2. A dimension mean is the mean
over papers, which reproduces the combined-scores summary (D 0.330). In the 47 cells where the coders were tied, a
third person settled the score and the lower score was kept; both figures plot those settled scores and Figure 2
labels each dimension with one value.

Labels follow the chapter's rubric table (Table 2) and its question headings, and use "decisions" throughout.
Every figure is drawn on a plain white background.

Input (read-only): paths.COMBINED_CELLS, the combined human score cells.
Outputs: data/figures/figure2_dimensions and figure3_variables (.png, .pdf, .svg), data/figures/figure_values.csv.

Exports: DIM_LABEL, VAR_LABEL, get_cells, get_dimension_means, get_variable_shares, set_figures.
Side effects: set_figures writes the three files above. Everything else is pure.
Run: python -m chapter1.figures.rubric
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Literal

import matplotlib
import numpy as np
from pydantic import BaseModel, Field

from chapter1.paths import COMBINED_CELLS, DATA

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

FIG_DATA = DATA / "figures"
DIMS = ["A", "B", "C", "D", "E", "F", "G"]
DIM_VARS = {"A": ["A1", "A2", "A3"], "B": ["B1", "B2"], "C": ["C1", "C2"], "D": ["D1", "D2", "D3"],
            "E": ["E1", "E2"], "F": ["F1", "F2"], "G": ["G1", "G2", "G3"]}
DIM_LABEL = {"A": "A  Which model was used",
             "B": "B  What the model did\nand who did which step",
             "C": "C  Why the model was set up that way",
             "D": "D  Which decisions were made by the AI,\nand what the researchers did with them",
             "E": "E  How the output was validated",
             "F": "F  How outputs became results",
             "G": "G  Whether the work can be replicated"}
VAR_LABEL = {"A1": "Model named", "A2": "Version or date", "A3": "Access method", "B1": "Tasks described",
             "B2": "Who did which step", "C1": "Setup rationale", "C2": "Alternatives considered",
             "D1": "Source of decisions", "D2": "Use of model decisions",
             "D3": "Selection of the final output", "E1": "Validation method", "E2": "Errors described",
             "F1": "Output to results", "F2": "Model-specific uncertainty", "G1": "Prompts shared",
             "G2": "Outputs shared", "G3": "Code and workflow shared"}
INK, KELP, LICHEN, SLATE, BAND = "#14302A", "#1E8A6E", "#B7791F", "#5C6B66", "#EEF2F0"
RAMP = ["#CFE3DD", "#7FB3A6", "#1E8A6E"]
Bound = Literal["lower", "upper"]


class Cell(BaseModel):
    """One combined score cell of a chapter paper."""

    paper: str = Field(..., description="Paper key")
    variable: str = Field(..., description="Rubric variable, e.g. D1")
    lower: int | None = Field(..., description="Lower-bound score 0 to 2, None if not scored")
    upper: int | None = Field(..., description="Upper-bound score 0 to 2, None if not scored")


class DimensionMean(BaseModel):
    """One dimension's mean on the 0 to 1 scale with a paper-bootstrap 95% interval."""

    dim: str = Field(..., description="Dimension letter")
    mean_lower: float = Field(..., description="Mean over papers at the lower bound")
    mean_upper: float = Field(..., description="Mean over papers at the upper bound")
    ci_low: float = Field(..., description="2.5th percentile of bootstrap means, lower bound")
    ci_high: float = Field(..., description="97.5th percentile of bootstrap means, lower bound")
    n_papers: int = Field(..., ge=1, description="Papers with any scored variable in the dimension")


class VariableShare(BaseModel):
    """One variable's shares of papers at 0, 1 and 2 (lower bound) and its mean on 0 to 1."""

    variable: str = Field(..., description="Rubric variable")
    n: int = Field(..., ge=1, description="Papers with a score")
    share0: float = Field(..., description="Share scoring 0")
    share1: float = Field(..., description="Share scoring 1")
    share2: float = Field(..., description="Share scoring 2")
    mean: float = Field(..., description="Mean score divided by 2")


def get_score(v: str) -> int | None:
    """Return a cell value as 0, 1 or 2, or None for blank or NA. Pure."""
    return int(v) if v.strip() in {"0", "1", "2"} else None


def get_cells(path: Path = COMBINED_CELLS) -> list[Cell]:
    """Return the combined cells of the chapter papers (in_chapter == yes). Reads path."""
    with path.open(newline="", encoding="utf-8") as fh:
        return [Cell(paper=r["paper_key"], variable=r["variable"], lower=get_score(r["lower"]),
                     upper=get_score(r["upper"])) for r in csv.DictReader(fh) if r["in_chapter"] == "yes"]


def get_paper_dim(cells: list[Cell], bound: Bound) -> dict[str, dict[str, float]]:
    """Return {dimension: {paper: mean of its scored variables / 2}} at one bound. Pure."""
    acc: dict[str, dict[str, list[int]]] = {d: {} for d in DIMS}
    for c in cells:
        s = c.lower if bound == "lower" else c.upper
        if s is not None:
            acc[c.variable[0]].setdefault(c.paper, []).append(s)
    return {d: {p: float(np.mean(v)) / 2 for p, v in ps.items()} for d, ps in acc.items()}


def get_dimension_means(cells: list[Cell], seed: int = 20261117, n_boot: int = 10000) -> list[DimensionMean]:
    """Return each dimension's mean at both bounds and a 95% paper-bootstrap interval at the lower bound. Pure
    (seeded)."""
    lo, hi = get_paper_dim(cells, "lower"), get_paper_dim(cells, "upper")
    rng = np.random.default_rng(seed)
    out = []
    for d in DIMS:
        x = np.array(list(lo[d].values()))
        boots = rng.choice(x, (n_boot, len(x))).mean(axis=1)
        out.append(DimensionMean(dim=d, mean_lower=float(x.mean()), mean_upper=float(np.mean(list(hi[d].values()))),
                                 ci_low=float(np.percentile(boots, 2.5)), ci_high=float(np.percentile(boots, 97.5)),
                                 n_papers=len(x)))
    return out


def get_variable_shares(cells: list[Cell]) -> list[VariableShare]:
    """Return each variable's shares at 0, 1, 2 and mean, at the lower bound, in rubric order. Pure."""
    out = []
    for v in [v for d in DIMS for v in DIM_VARS[d]]:
        s = [c.lower for c in cells if c.variable == v and c.lower is not None]
        n = len(s)
        out.append(VariableShare(variable=v, n=n, share0=s.count(0) / n, share1=s.count(1) / n,
                                 share2=s.count(2) / n, mean=float(np.mean(s)) / 2))
    return out


def set_style() -> None:
    """Set the shared matplotlib style with white backgrounds. Side effect: mutates matplotlib rcParams."""
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
                         "font.weight": "bold", "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
                         "axes.facecolor": "white", "figure.facecolor": "white", "savefig.facecolor": "white"})


def set_save(fig, path: Path) -> None:
    """Save fig on a white background as PNG (300 dpi) and as vector PDF and SVG beside it, then close it.
    Fonts are embedded as TrueType in the PDF, as journals require. Side effect: writes path and its .pdf/.svg."""
    for ax in fig.axes:
        ax.set_facecolor("white")
    fig.patch.set_facecolor("white")
    with plt.rc_context({"pdf.fonttype": 42, "svg.fonttype": "none"}):
        fig.savefig(path, dpi=300, facecolor="white", bbox_inches="tight")
        fig.savefig(path.with_suffix(".pdf"), facecolor="white", bbox_inches="tight")
        fig.savefig(path.with_suffix(".svg"), facecolor="white", bbox_inches="tight")
    plt.close(fig)


def get_value_label(m: DimensionMean) -> str:
    """Return the dot label: the mean on the settled scores (lower score kept in the 47 tied cells). Pure."""
    return f"{m.mean_lower:.2f}"


# Both figures are drawn at their print size (7 in wide, about the 6.5 in dissertation text block and the 183 mm
# journal double column) with print point sizes, smallest 9 pt, so text is not shrunk when the figure is placed.
def set_figure2(means: list[DimensionMean], path: Path) -> None:
    """Draw the seven dimension means with intervals, D highlighted. Side effect: writes path."""
    fig, ax = plt.subplots(figsize=(7, 3.9))
    order = [m for m in means][::-1]
    n = max(m.n_papers for m in means)
    for i, m in enumerate(order):
        color = LICHEN if m.dim == "D" else KELP
        if m.dim == "D":
            ax.add_patch(Rectangle((0, i - 0.45), 1.0, 0.9, color=BAND, zorder=0, lw=0))
        ax.plot([m.ci_low, m.ci_high], [i, i], color=color, lw=2, zorder=2)
        ax.scatter([m.mean_lower], [i], s=70, color=color, zorder=3)
        ax.text(m.ci_high + 0.02, i, get_value_label(m), va="center", fontsize=10, color=INK)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([DIM_LABEL[m.dim] for m in order], fontsize=9.5)
    ax.set_xlim(0, 1.0)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xticklabels(["0", "0.25", "0.5", "0.75", "1"], fontsize=9.5)
    ax.set_xlabel(f"Mean score per paper, 0 (absent) to 1 (complete), {n} papers", fontsize=9, color=SLATE)
    ax.grid(axis="x", color="#E3E8E5", lw=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    set_save(fig, path)


def set_figure3(shares: list[VariableShare], path: Path) -> None:
    """Draw every variable's shares at 0, 0.5 and 1 with its mean, grouped by dimension. Side effect: writes path."""
    fig, ax = plt.subplots(figsize=(7, 5.9))
    ypos, labels, y = [], [], 0.0
    rows = shares[::-1]
    prev = None
    for r in rows:
        if prev is not None and r.variable[0] != prev:
            y += 0.6
        ypos.append(y)
        labels.append(f"{r.variable}  {VAR_LABEL[r.variable]}")
        prev = r.variable[0]
        y += 1
    for yy, r in zip(ypos, rows):
        left = 0.0
        for k, s in enumerate((r.share0, r.share1, r.share2)):
            ax.barh(yy, s, left=left, color=RAMP[k], edgecolor="white", height=0.82,
                    label=["0  absent", "0.5  partial", "1  complete"][k] if yy == ypos[0] else None)
            if s >= 0.07:
                ax.text(left + s / 2, yy, f"{s:.0%}", ha="center", va="center", fontsize=9,
                        color=INK if k < 2 else "white")
            left += s
        ax.text(1.03, yy, f"{r.mean:.2f}", va="center", fontsize=9.5, color=INK)
    ax.text(1.03, max(ypos) + 1.0, "mean\n(0 to 1)", fontsize=9, color=SLATE, va="bottom")
    ax.set_yticks(ypos)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlim(0, 1.0)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=9)
    n = max(r.n for r in shares)
    ax.set_xlabel(f"Share of the {n} papers scoring 0 (absent), 0.5 (partial) or 1 (complete)", fontsize=9,
                  color=SLATE)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=3, frameon=False, fontsize=9)
    set_save(fig, path)


def set_figures(out: Path = FIG_DATA) -> tuple[list[DimensionMean], list[VariableShare]]:
    """Build both figures and the value table from the combined cells. Side effect: writes three files in out."""
    out.mkdir(parents=True, exist_ok=True)
    set_style()
    cells = get_cells()
    means, shares = get_dimension_means(cells), get_variable_shares(cells)
    set_figure2(means, out / "figure2_dimensions.png")
    set_figure3(shares, out / "figure3_variables.png")
    with (out / "figure_values.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item", "n", "mean_lower", "mean_upper", "ci_low", "ci_high", "share0", "share1", "share2"])
        for m in means:
            w.writerow([m.dim, m.n_papers, f"{m.mean_lower:.4f}", f"{m.mean_upper:.4f}", f"{m.ci_low:.4f}",
                        f"{m.ci_high:.4f}", "", "", ""])
        for r in shares:
            w.writerow([r.variable, r.n, f"{r.mean:.4f}", "", "", "", f"{r.share0:.4f}", f"{r.share1:.4f}",
                        f"{r.share2:.4f}"])
    return means, shares


if __name__ == "__main__":
    ms, _ = set_figures()
    print(" ".join(f"{m.dim} {get_value_label(m)}" for m in ms))
