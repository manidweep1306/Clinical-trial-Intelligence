"""IEEE-ready 300-DPI figures for the MOSAIC+ paper.

Reads the recorded benchmark numbers from eval/benchmark_summary.md and the
gold-set numbers from eval/gold_eval_results.md. The values are copied as
constants so the script runs without the eval outputs, and each constant names
the file it came from.

Run (from the repository root):
    ..\\.venv\\Scripts\\python.exe paper/plot_results.py

Outputs:
    paper/fig_latency_calls.png   latency and cloud calls per arm
    paper/fig_cost_f1.png         cost per query and gold-set F1
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import rcParams  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent

# Source: eval/benchmark_summary.md, "Four-arm summary" table.
# Mean +/- std over the recorded runs (baseline 5, mosaic 5, symbolic_only 15,
# neuro_symbolic 15 query runs).
ARMS = ["baseline", "mosaic", "symbolic_only", "neuro_symbolic"]
LABELS = {
    "baseline": "Baseline\n(all-cloud)",
    "mosaic": "MOSAIC\n(hybrid)",
    "symbolic_only": "Symbolic\nonly",
    "neuro_symbolic": "Neuro-\nsymbolic",
}
LATENCY_MEAN = {"baseline": 98.32, "mosaic": 93.77, "symbolic_only": 3.15, "neuro_symbolic": 9.49}
LATENCY_STD = {"baseline": 9.10, "mosaic": 148.01, "symbolic_only": 0.07, "neuro_symbolic": 5.26}
CLOUD_MEAN = {"baseline": 44.40, "mosaic": 6.80, "symbolic_only": 0.00, "neuro_symbolic": 2.60}
CLOUD_STD = {"baseline": 4.03, "mosaic": 3.37, "symbolic_only": 0.00, "neuro_symbolic": 1.96}
USD_MEAN = {"baseline": 0.000000, "mosaic": 0.010400, "symbolic_only": 0.000000, "neuro_symbolic": 0.003400}
USD_STD = {"baseline": 0.000000, "mosaic": 0.005748, "symbolic_only": 0.000000, "neuro_symbolic": 0.001744}

# Source: eval/gold_eval_results.md, "Metrics" table, run 2026-12-22.
# symbolic_only and neuro_symbolic are the full 50-study gold set. The LLM bar
# is the 12-study subset (Gemini 2.5 Flash, three batches of four). Baseline
# and mosaic have no gold-set run in the repo, so they get no bar.
GOLD_F1 = {"symbolic_only": 0.98, "neuro_symbolic": 0.98, "llm_gemini": 1.00}
GOLD_NOT_MEASURED = ["baseline", "mosaic"]
# Panel (b) order: the four arms plus the LLM subset bar at the right.
F1_ORDER = ["baseline", "mosaic", "symbolic_only", "neuro_symbolic", "llm_gemini"]

COLORS = {
    "baseline": "#4d4d4d",
    "mosaic": "#1f6feb",
    "symbolic_only": "#2e8b57",
    "neuro_symbolic": "#c2410c",
}

# Gold-set panel (b) labels and colours, including the LLM subset bar.
F1_LABELS = {
    **LABELS,
    "llm_gemini": "LLM\n(Gemini 2.5\nFlash)",
}
F1_COLORS = {**COLORS, "llm_gemini": "#7c3aed"}

# Two-column IEEE text width is 7.16 in (181.8 mm).
FULL_WIDTH_IN = 7.16
DPI = 300
LOG_BOTTOM = 1.0  # log-scale bar base for the latency panel


def _style() -> None:
    rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "DejaVu Serif", "serif"],
            "mathtext.fontset": "dejavuserif",
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7,
            "axes.linewidth": 0.6,
            "grid.linewidth": 0.4,
            "grid.color": "#cccccc",
            "axes.axisbelow": True,
            "figure.dpi": DPI,
            "savefig.dpi": DPI,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.02,
        }
    )


def _clean_axes(ax) -> None:
    ax.grid(axis="y", linestyle=":", linewidth=0.4)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def _bars(ax, means, stds=None, log: bool = False):
    values = [means[a] for a in ARMS]
    bottom = LOG_BOTTOM if log else 0.0
    heights = [v - bottom for v in values] if log else values
    kwargs = {}
    if stds is not None:
        kwargs = {
            "yerr": [stds[a] for a in ARMS],
            "capsize": 2.5,
            "error_kw": {"elinewidth": 0.7, "capthick": 0.7},
        }
    bars = ax.bar(
        range(len(ARMS)),
        heights,
        bottom=bottom,
        width=0.62,
        color=[COLORS[a] for a in ARMS],
        edgecolor="black",
        linewidth=0.5,
        **kwargs,
    )
    ax.set_xticks(range(len(ARMS)))
    ax.set_xticklabels([LABELS[a] for a in ARMS])
    _clean_axes(ax)
    return bars


def _label(ax, x: float, y: float, text: str, fontsize: float = 7) -> None:
    ax.annotate(
        text,
        xy=(x, y),
        xytext=(0, 4),
        textcoords="offset points",
        ha="center",
        va="bottom",
        fontsize=fontsize,
    )


def figure_latency_calls() -> Path:
    fig, (ax_lat, ax_calls) = plt.subplots(1, 2, figsize=(FULL_WIDTH_IN, 2.6))

    # (a) latency: log scale, because the arms span 3 s to 100 s and the
    # mosaic std (148.01 s) would otherwise push the axis below zero. The std
    # is printed under each value instead of drawn as an error bar.
    _bars(ax_lat, LATENCY_MEAN, log=True)
    ax_lat.set_yscale("log")
    ax_lat.set_ylim(LOG_BOTTOM, 400)
    ax_lat.set_title("(a) Wall-clock latency per query")
    ax_lat.set_ylabel("Latency (s, log scale)")
    for i, arm in enumerate(ARMS):
        _label(ax_lat, i, LATENCY_MEAN[arm], f"{LATENCY_MEAN[arm]:.2f}")
        ax_lat.annotate(
            f"$\\pm${LATENCY_STD[arm]:.2f}",
            xy=(i, LATENCY_MEAN[arm]),
            xytext=(0, -10),
            textcoords="offset points",
            ha="center",
            va="top",
            fontsize=6.3,
            color="#444444",
        )

    # (b) cloud calls: linear scale, labels sit above the error caps.
    _bars(ax_calls, CLOUD_MEAN, CLOUD_STD)
    ax_calls.set_ylim(0, 56)
    ax_calls.set_title("(b) Cloud LLM calls per query")
    ax_calls.set_ylabel("Cloud calls per run")
    for i, arm in enumerate(ARMS):
        top = CLOUD_MEAN[arm] + CLOUD_STD[arm]
        _label(ax_calls, i, top, f"{CLOUD_MEAN[arm]:.1f}")
    ax_calls.annotate(
        "symbolic tier: 0 LLM calls",
        xy=(0.98, 0.62),
        xycoords="axes fraction",
        ha="right",
        fontsize=6.5,
        color="#444444",
    )

    fig.tight_layout(w_pad=1.4)
    out = OUT_DIR / "fig_latency_calls.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def figure_cost_f1() -> Path:
    fig, (ax_cost, ax_f1) = plt.subplots(1, 2, figsize=(FULL_WIDTH_IN, 2.6))

    # (a) estimated cost per run.
    _bars(ax_cost, USD_MEAN, USD_STD)
    ax_cost.set_ylim(0, 0.0195)
    ax_cost.set_title("(a) Estimated cost per query")
    ax_cost.set_ylabel("USD per run (Gemini list price)")
    for i, arm in enumerate(ARMS):
        top = USD_MEAN[arm] + USD_STD[arm]
        ax_cost.annotate(
            f"${USD_MEAN[arm]:.4f}",
            xy=(i, top),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=7,
        )

    # (b) gold-set F1: only the rows with a measured score get a bar.
    measured = [i for i, a in enumerate(F1_ORDER) if a in GOLD_F1]
    ax_f1.bar(
        measured,
        [GOLD_F1[F1_ORDER[i]] for i in measured],
        width=0.62,
        color=[F1_COLORS[F1_ORDER[i]] for i in measured],
        edgecolor="black",
        linewidth=0.5,
    )
    for i in measured:
        _label(ax_f1, i, GOLD_F1[F1_ORDER[i]], f"{GOLD_F1[F1_ORDER[i]]:.2f}")
    for arm in GOLD_NOT_MEASURED:
        ax_f1.annotate(
            "not measured",
            xy=(F1_ORDER.index(arm), 0.05),
            ha="center",
            va="bottom",
            fontsize=6.3,
            color="#666666",
            style="italic",
        )
    ax_f1.set_xticks(range(len(F1_ORDER)))
    ax_f1.set_xticklabels([F1_LABELS[a] for a in F1_ORDER])
    ax_f1.set_ylim(0, 1.18)
    ax_f1.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_f1.set_title("(b) Gold-set F1 (symbolic $n$=50, LLM $n$=12)")
    ax_f1.set_ylabel("F1")
    _clean_axes(ax_f1)

    fig.tight_layout(w_pad=1.4)
    out = OUT_DIR / "fig_cost_f1.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def main() -> None:
    _style()
    for path in (figure_latency_calls(), figure_cost_f1()):
        print(f"wrote {path.relative_to(OUT_DIR.parent)}")


if __name__ == "__main__":
    main()
