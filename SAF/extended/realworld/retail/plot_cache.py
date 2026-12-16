"""Compare retail policy miss fractions against SIEVE on matched page streams."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / "cache_policies"
OUT = HERE.parents[3] / "TOSEM_Overleaf_v2" / "figues" / "retail_cache.pdf"
CAPACITIES = (16, 64, 128, 256)
PANELS = (("3L", "3L-Cache"), ("S4FIFO", "S4-FIFO"))


def read_counts(path):
    result = {}
    with path.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = int(row["seed"]), int(row["capacity_pages"]), row["policy"]
            if key in result:
                raise ValueError(f"Duplicate replay {key}")
            result[key] = int(row["misses"]), int(row["requests"]), row["sha256_reads"]
    return result


def difference(records, seed, capacity, policy):
    misses, requests, digest = records[seed, capacity, policy]
    reference, ref_count, ref_digest = records[seed, capacity, "SIEVE"]
    if requests != ref_count or digest != ref_digest:
        raise ValueError(f"Mismatched page stream for {policy}, capacity {capacity}")
    return 100 * (misses - reference) / requests


def require_matplotlib_panel_alignment(fig, axes):
    """Check that the exported pair has matching widths and vertical bounds."""
    fig.canvas.draw()
    width_pt, height_pt = fig.get_size_inches() * 72
    left, right = (ax.get_position() for ax in axes)
    errors_pt = (
        (left.width - right.width) * width_pt,
        (left.y0 - right.y0) * height_pt,
        (left.y1 - right.y1) * height_pt,
    )
    if max(abs(value) for value in errors_pt) > 1.5:
        raise ValueError(f"Misaligned retail figure axes, in points: {errors_pt}")


def make_figure(sessions, lifetime):
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans", "Arial"],
        "font.size": 8.5, "pdf.fonttype": 42, "svg.fonttype": "none",
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.spines.left": False, "axes.edgecolor": "#657179",
        "axes.linewidth": 0.6, "xtick.major.width": 0.6,
    })
    fig, axes = plt.subplots(1, 2, figsize=(6.12, 2.55), sharey=True)
    fig.subplots_adjust(left=0.152, right=0.977, top=0.735, bottom=0.245, wspace=0.17)
    for ax, (policy, name) in zip(axes, PANELS):
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#DCE1E3", linewidth=0.55)
        ax.axvline(0, color="#647178", lw=0.8, zorder=1)
        for y, capacity in enumerate(CAPACITIES):
            for seed in range(5):
                x = difference(sessions, seed, capacity, policy)
                ax.plot(x, y - 0.25 + 0.085 * seed, marker="o", ls="none",
                        ms=2.9, mec="#15586D", mfc="white", mew=0.85)
            x = difference(lifetime, 0, capacity, policy)
            ax.plot(x, y + 0.245, marker="D", ls="none", ms=4.1, color="#A95417")
        ax.set_title(name, loc="left", weight="bold", fontsize=9.4, pad=5)
        ax.set_xlim(-1.85, 2.45)
        ax.set_xticks([-1, 0, 1, 2])
        ax.set_ylim(3.52, -0.55)
        ax.tick_params(axis="y", length=0, pad=5)
    axes[0].set_yticks(range(len(CAPACITIES)), [f"{c} pages" for c in CAPACITIES])
    handles = [
        Line2D([], [], marker="o", ms=3.7, ls="none", mec="#15586D",
               mfc="white", label="Five training windows"),
        Line2D([], [], marker="D", ms=4, ls="none", color="#A95417",
               label="One uninterrupted history"),
    ]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.56, 1.01),
               frameon=False, ncol=2, columnspacing=1.8, handlelength=1.1)
    fig.text(0.56, 0.042, "Miss rate minus SIEVE miss rate (percentage points)",
             ha="center", va="bottom")
    require_matplotlib_panel_alignment(fig, axes)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=Path, default=CACHE / "retail_sessions.csv")
    parser.add_argument("--lifetime", type=Path, default=CACHE / "retail_lifetime.csv")
    parser.add_argument("--output", type=Path, default=OUT,
                        help="Figure path, e.g. retail_cache.pdf, retail_cache.svg or retail_cache.tiff")
    args = parser.parse_args()
    fig = make_figure(read_counts(args.sessions), read_counts(args.lifetime))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=600)
    plt.close(fig)


if __name__ == "__main__":
    main()
