"""Plot paired changes in mutable TCP latency from the original per-call timings."""

import argparse
import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[3] / "TOSEM_Overleaf_v2" / "figues" / "mutable_tcp.pdf"
GUARDED = "GuardedPlanEager4K"
CONTROLS = ("PageDelta4K", "StaticFieldDelta4K")
DATASETS = (("optdigits", "Digit search"), ("bikeshare", "Hourly rentals"))
MARKERS = (
    ("o", "#15586D", "Full-page delta"),
    ("s", "#A95417", "Static-field delta"),
)


def window_means(raw, dataset):
    sessions = sorted(
        (s for s in raw["sessions"] if s["dataset"] == dataset),
        key=lambda s: s["seed"],
    )
    if [s["seed"] for s in sessions] != list(range(5)):
        raise ValueError(f"Expected five ordered windows for {dataset}")
    means = {}
    for method in (GUARDED, *CONTROLS):
        by_window = []
        for session in sessions:
            rows = [r for r in session["rows"] if r["protocol"] == method]
            if sorted(r["call"] for r in rows) != list(range(96)):
                raise ValueError(f"Incomplete matched session for {dataset}/{method}")
            by_window.append(mean(r["ns"] for r in rows))
        # Equal session lengths give every call the same weight in the pooled entry.
        means[method] = [*by_window, mean(by_window)]
    return means


def make_figure(raw):
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 8.5, "pdf.fonttype": 42,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.spines.left": False, "axes.edgecolor": "#657179",
        "axes.linewidth": 0.6, "xtick.major.width": 0.6,
    })
    fig, axes = plt.subplots(1, 2, figsize=(6.12, 2.74), sharey=True)
    fig.subplots_adjust(left=0.14, right=0.98, top=0.76, bottom=0.23, wspace=0.16)
    for ax, (dataset, title) in zip(axes, DATASETS):
        means = window_means(raw, dataset)
        ax.axhspan(4.55, 5.45, color="#EDF1F2", zorder=0)
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#D7DFE2", linewidth=0.55)
        ax.axvline(0, color="#5F686F", lw=0.85, zorder=1)
        for method, (marker, color, _), offset in zip(CONTROLS, MARKERS, (-0.15, 0.15)):
            changes = [100 * (a / b - 1) for a, b in zip(means[GUARDED], means[method])]
            ax.plot(changes, [y + offset for y in range(6)], marker=marker,
                    ls="none", ms=4.15, mec=color, mfc="white", mew=1.15)
        ax.set_title(title, fontsize=9.3, weight="bold", loc="left", pad=5)
        ax.set_xlim(-40, 40)
        ax.set_xticks([-40, -20, 0, 20, 40])
        ax.set_ylim(5.51, -0.51)
        ax.tick_params(axis="y", length=0, pad=5)
    axes[0].set_yticks(range(6), [f"Seed {s}" for s in range(5)] + ["Pooled"])
    handles = [
        Line2D([], [], marker=m, color=c, ls="none", ms=4.5, mfc="white",
               mew=1.15, label=label)
        for m, c, label in MARKERS
    ]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.55, 1.01),
               ncol=2, frameon=False, handlelength=1.15, columnspacing=2)
    fig.text(0.56, 0.028, "Change in mean latency with guarded retention (%)",
             ha="center", va="bottom")
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=HERE / "tcp_extended_results.json")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    fig = make_figure(json.loads(args.input.read_bytes()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, metadata={"Title": "Matched changes in mutable TCP latency"})
    plt.close(fig)


if __name__ == "__main__":
    main()
