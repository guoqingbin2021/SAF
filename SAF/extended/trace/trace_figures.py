"""Create three vector figures. Run trace_analysis.py first.

Use --audit-tools PATH to additionally run the external panel-alignment audit.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.ticker import FixedLocator, ScalarFormatter

from trace_analysis import HERE, SAF_DIR, RTTS, UPLINKS, evaluate


OUT = SAF_DIR.parent / "TOSEM_Overleaf" / "figues"
APPS = ["RoiDetector", "KalmanTracker", "SensorAnomaly", "ARMap", "Planner",
        "TileEnhancer", "IntentAssistant", "OnlineLearner", "KeywordSpotter", "HARClassifier"]
PALETTE = {"SAF": "#14586B", "Lazy": "#B76822", "Delta": "#74717E"}
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.linewidth": .6,
    "pdf.fonttype": 42, "ps.fonttype": 42, "axes.edgecolor": "#535D64",
    "xtick.color": "#31393D", "ytick.color": "#31393D", "text.color": "#18252C",
    "axes.labelcolor": "#18252C", "xtick.major.width": .6, "ytick.major.width": .6,
    "axes.spines.top": False, "axes.spines.right": False, "axes.unicode_minus": False,
    "savefig.facecolor": "white",
})


def read_rows(name):
    with (HERE / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def export(fig, name, aligned_axes=None, audit_path=None):
    OUT.mkdir(parents=True, exist_ok=True)
    if aligned_axes and audit_path:
        sys.path.insert(0, str(audit_path))
        from audit_panel_alignment import require_matplotlib_panel_alignment
        require_matplotlib_panel_alignment(fig, axes=aligned_axes, json_out=HERE / f"{name}_alignment.json")
    fig.savefig(OUT / f"{name}.pdf")
    plt.close(fig)


def reductions():
    data = [r for r in read_rows("session_metrics.csv") if r["phase"] == "session" and r["profile"] == "LTE"]
    fig, ax = plt.subplots(figsize=(6.15, 3.68))
    fig.subplots_adjust(left=.235, right=.978, bottom=.15, top=.87)
    yy = np.arange(len(APPS))
    ax.axhspan(7.5, 9.5, color="#EFF1F2", zorder=0)
    for metric, shift, color, label in [
            ("up_bytes", -.17, "#83AAB4", "Uplink bytes"),
            ("latency_ms", .17, PALETTE["SAF"], "Modeled mean latency")]:
        vals = np.array([[float(r["reduction_pct"]) for r in data if r["app"] == app and r["metric"] == metric]
                         for app in APPS])
        centers = np.median(vals, axis=1)
        err = np.stack([centers - vals.min(axis=1), vals.max(axis=1) - centers])
        ax.barh(yy + shift, centers, height=.29, color=color, label=label, zorder=2)
        ax.errorbar(centers, yy + shift, xerr=err, fmt="none", ecolor="#252F37", elinewidth=.9,
                    capsize=1.65, capthick=.7, zorder=3)
    ax.set_yticks(yy, APPS)
    ax.set_ylim(9.6, -.6)
    ax.set_xlim(-3, 102)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xlabel("Reduction relative to the best offload baseline (%)")
    ax.grid(axis="x", color="#D8DDE0", linewidth=.5)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.axvline(0, color="#5D6A72", linewidth=.65)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.005), borderaxespad=0,
              ncol=2, frameon=False, handlelength=1.5, columnspacing=1.8)
    export(fig, "trace_reductions")


def call_phases(audit_path):
    names = ["TileEnhancer", "SensorAnomaly"]
    traces = {app: {m: [] for m in PALETTE} for app in names}
    for seed in range(3):
        for row in json.loads((SAF_DIR / "results" / f"bench_final_s{seed}.json").read_text(encoding="utf8")):
            if row["app"] not in traces:
                continue
            for method in PALETTE:
                r = row["strategies"][method]
                c = (*[np.array(r[k]) for k in ("up", "down", "rtt", "t_plan")], np.array(row["exec"]))
                lat, _ = evaluate(c, 10, 40, 45, 3)
                traces[row["app"]][method].append(1000 * lat)
    calls = np.arange(1, 31)
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(6.15, 2.76))
    fig.subplots_adjust(left=.11, right=.978, bottom=.18, top=.75, wspace=.18)
    for i, (app, ax) in enumerate(zip(names, axes)):
        for method, style, marker in [("SAF", "-", "o"), ("Lazy", "--", "s"), ("Delta", ":", "^")]:
            vals = np.array(traces[app][method])
            color = PALETTE[method]
            ax.fill_between(calls, vals.min(axis=0), vals.max(axis=0), color=color, alpha=.12, linewidth=0)
            ax.plot(calls, np.median(vals, axis=0), linestyle=style, linewidth=1.15,
                    marker=marker, markersize=2.4, markevery=[0, 9, 19, 29], color=color,
                    label=method, zorder=4 if method == "SAF" else 3)
        ax.set_title(f"({chr(97+i)})  {app}", loc="left", fontsize=9.2, fontweight="semibold", pad=7)
        ax.set_yscale("log")
        ax.set_xticks([1, 10, 20, 30])
        ax.set_xlim(.3, 30.7)
        ax.set_xlabel("Call in session")
        ax.set_ylim(39, 83000)
        ax.yaxis.set_major_locator(FixedLocator([100, 1000, 10000]))
        ax.yaxis.set_major_formatter(ScalarFormatter())
        ax.tick_params(which="minor", length=0)
        ax.grid(axis="y", which="major", linewidth=.5, color="#D8DDE0")
    axes[0].set_ylabel("Modeled LTE latency (ms)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(.53, .993),
               ncol=3, frameon=False, columnspacing=2.1)
    export(fig, "trace_phases", list(axes), audit_path)


def sensitivity(audit_path):
    rows = read_rows("bandwidth_rtt_grid.csv")
    cmap = LinearSegmentedColormap.from_list("workload_count", ["#F3F6F7", "#C3DCE0", "#71A7AF", "#276F7E", "#124656"])
    norm = Normalize(0, 10)
    metrics = [("saf_faster_than_local", "SAF"), ("any_baseline_faster_than_local", "Best baseline")]
    fig, axes = plt.subplots(2, 2, figsize=(6.15, 3.92), sharex=True, sharey=True)
    fig.subplots_adjust(left=.125, right=.984, bottom=.13, top=.907, wspace=.15, hspace=.37)
    for i, (metric, label) in enumerate(metrics):
        for j, delta in enumerate((3, 10)):
            ax = axes[i, j]
            block = np.array([[int(np.median([int(r[metric]) for r in rows
                              if int(r["up_mbps"]) == up and int(r["rtt_ms"]) == rtt and int(r["delta"]) == delta]))
                              for up in UPLINKS] for rtt in RTTS])
            xx, yy = np.arange(len(UPLINKS) + 1) - .5, np.arange(len(RTTS) + 1) - .5
            ax.pcolormesh(xx, yy, block, cmap=cmap, norm=norm, linewidth=.35, edgecolor="white")
            for y, x in np.ndindex(block.shape):
                count = block[y, x]
                ax.text(x, y, str(count), ha="center", va="center",
                        color="white" if count >= 6 else "#142A35", fontsize=8)
            ax.set_yticks(np.arange(len(RTTS)), RTTS)
            ax.set_xticks(np.arange(len(UPLINKS)), UPLINKS)
            ax.set_ylim(len(RTTS) - .5, -.5)
            ax.tick_params(length=0, pad=3)
            for spine in ax.spines.values():
                spine.set_visible(False)
            if i == 1:
                ax.set_xlabel("Uplink (Mbps)")
            if j == 0:
                ax.set_ylabel("RTT (ms)")
            ax.set_title(f"({chr(97+2*i+j)})  {label},  {delta}× slower client", loc="left",
                         fontweight="semibold", fontsize=8.8, pad=6)
    export(fig, "trace_sensitivity", list(axes.flat), audit_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-tools", type=Path)
    args = parser.parse_args()
    reductions()
    call_phases(args.audit_tools)
    sensitivity(args.audit_tools)
