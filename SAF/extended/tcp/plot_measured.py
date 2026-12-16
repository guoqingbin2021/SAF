"""Plot measured TCP calls and the three seed means from tcp_results.json."""
import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D


HERE = Path(__file__).resolve().parent
DEFAULT_OUTPUT = HERE.parents[2] / "TOSEM_Overleaf" / "figues" / "tcp_measured.pdf"
APPS = ("SensorAnomaly", "Planner")
METHODS = ("FullRoundTrip", "FullInput", "PlanRead")
STYLES = (("#15586D", "o", "-"), ("#A95313", "^", "--"), ("#685784", "s", "-."))


def measurements(report, app, method, seed):
    """Validate all ten retained calls and convert their elapsed times to ms."""
    group = sorted((r for r in report["rows"] if (r["app"], r["method"], r["seed"]) == (app, method, seed)),
                   key=lambda row: row["call"])
    if [r["call"] for r in group] != list(range(1, 11)):
        raise ValueError(f"Incomplete or duplicated call sequence for {app}, {method}, seed {seed}")
    if not all(r["return_ok"] and r["client_state_ok"] for r in group):
        raise ValueError(f"Reference mismatch for {app}, {method}, seed {seed}")
    return np.array([r["ns"] for r in group], dtype=float) / 1e6


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=HERE / "tcp_results.json")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--audit-tools", type=Path, help="Optional path to the panel alignment tool")
    cfg = parser.parse_args()
    report = json.loads(cfg.input.read_text(encoding="utf8"))
    if report["seeds"] != [0, 1, 2] or report["calls_per_seed"] != 10 or len(report["rows"]) != 180:
        raise ValueError("The expected design is two workloads, three protocols, three seeds, and ten calls")
    archived = {(r["app"], r["method"]): r for r in report["summary"]}
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans", "Arial"],
        "font.size": 8.4, "axes.labelcolor": "#253238", "axes.edgecolor": "#647279",
        "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": .65,
        "xtick.color": "#27353E", "ytick.color": "#27353E", "xtick.major.width": .6,
        "ytick.major.width": .6, "pdf.fonttype": 42, "svg.fonttype": "none",
    })
    fig, axes = plt.subplots(1, 2, figsize=(6.15, 2.72))
    fig.subplots_adjust(left=.10, right=.98, top=.75, bottom=.16, wspace=.32)
    xx = np.arange(len(METHODS))
    for i, (app, ax) in enumerate(zip(APPS, axes)):
        for seed, (color, marker, style) in enumerate(STYLES):
            means = []
            # A deterministic horizontal dodge separates coincident seed means.
            x_seed = xx + (seed - 1) * .065
            for j, method in enumerate(METHODS):
                ms = measurements(report, app, method, seed)
                means.append(float(ms.mean()))
                np.testing.assert_allclose(means[-1], archived[(app, method)]["mean_ms_by_seed"][str(seed)])
                ax.scatter(x_seed[j] + np.linspace(-.032, .032, len(ms)), ms, s=7,
                           color="#B7BFC4", edgecolors="none", zorder=2)
            ax.plot(x_seed, means, color=color, marker=marker, linestyle=style, linewidth=1.25,
                    markerfacecolor="white", markeredgewidth=1.15, markersize=4.2, zorder=4)
        ax.set_title(f"({chr(97+i)})  {app}", loc="left", fontsize=9.2, fontweight="semibold", pad=7)
        ax.set_xticks(xx, METHODS, fontsize=8)
        ax.set_xlim(-.33, 2.33)
        ax.set_ylabel("Measured latency (ms)")
        ax.set_ylim((230, 345) if i == 0 else (0, 49))
        ax.set_yticks([240, 260, 280, 300, 320, 340] if i == 0 else [0, 10, 20, 30, 40])
        ax.grid(axis="y", color="#D6DDE0", linewidth=.55)
        ax.tick_params(axis="x", length=0, pad=6)
    handles = [Line2D([], [], color=c, marker=m, linestyle=ls, lw=1.25, markersize=4.2,
                      markerfacecolor="white", label=f"Seed {k} mean") for k, (c, m, ls) in enumerate(STYLES)]
    handles.append(Line2D([], [], linestyle="none", marker="o", color="#B7BFC4",
                          markersize=3.5, label="Individual call"))
    fig.legend(handles=handles, loc="upper center", frameon=False, ncol=4,
               bbox_to_anchor=(.52, 1.0), columnspacing=1.55, handlelength=1.9)
    if cfg.audit_tools:
        sys.path.insert(0, str(cfg.audit_tools))
        from audit_panel_alignment import require_matplotlib_panel_alignment
        require_matplotlib_panel_alignment(fig, axes=list(axes))
    cfg.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(cfg.output)
    plt.close(fig)


if __name__ == "__main__":
    main()
