"""Turn per-call traces into latency / energy under network profiles, statistics, tables, figures."""
import glob
import json
import sys

import numpy as np
from scipy.stats import wilcoxon

DEV = 3.0            # device CPU is 3x slower than the measurement PC
SER = 1.0e9          # (de)serialisation / copy throughput on the PC, bytes/s
P_CPU, P_TX, P_RX, P_IDLE = 2.0, 1.25, 1.0, 0.3
NETS = {             # up Mbps, down Mbps, RTT s
    "WiFi": (80, 200, 0.008),
    "5G": (50, 300, 0.015),
    "LTE": (10, 40, 0.045),
    "Weak": (3, 10, 0.080),
}
BASE = ["Full", "FieldPrune", "Delta", "FieldDelta", "Lazy"]
ABL = ["SAF-noCache", "SAF-noRegion", "SAF-noWriteSet", "SAF-noDefer"]
CONTROL = {"KeywordSpotter", "HARClassifier"}


def load(tag="main"):
    runs = {}
    for f in sorted(glob.glob(f"results/bench_{tag}_s*.json")):
        for app in json.load(open(f)):
            runs.setdefault(app["app"], []).append(app)
    return runs


def model(app_run, s, net):
    up_bw, dn_bw, rtt = NETS[net]
    r = app_run["strategies"][s]
    up, dn = np.array(r["up"], float), np.array(r["down"], float)
    n_rtt = np.array(r["rtt"], float)
    t_plan = np.array(r["t_plan"], float)
    ex = np.array(app_run["exec"], float)
    t_dev = DEV * (t_plan + (up + dn) / SER)
    t_tx, t_rx = up * 8 / (up_bw * 1e6), dn * 8 / (dn_bw * 1e6)
    t_srv = ex + (up + dn) / SER
    lat = t_dev + t_tx + t_rx + n_rtt * rtt + t_srv
    en = P_CPU * t_dev + P_TX * t_tx + P_RX * t_rx + P_IDLE * (n_rtt * rtt + t_srv)
    return lat, en


def a12(x, y):
    """P(X < Y) + .5 P(X = Y) : probability that SAF (x) is lower than the baseline (y)."""
    x, y = np.asarray(x), np.asarray(y)
    gt = (x[:, None] < y[None, :]).mean()
    eq = (x[:, None] == y[None, :]).mean()
    return gt + 0.5 * eq


def collect(runs, strategies):
    """M[app][net][strategy] = dict(metric -> per-call array over seeds x calls)"""
    M = {}
    for app, rs in runs.items():
        M[app] = {}
        for net in NETS:
            M[app][net] = {}
            for s in strategies:
                if s not in rs[0]["strategies"]:
                    continue
                L, E, U, D, R, OK, FA, TP = [], [], [], [], [], 0, 0, []
                for r in rs:
                    lat, en = model(r, s, net)
                    L.append(lat); E.append(en)
                    U.append(r["strategies"][s]["up"]); D.append(r["strategies"][s]["down"])
                    R.append(r["strategies"][s]["rtt"]); TP.append(r["strategies"][s]["t_plan"])
                    OK += r["strategies"][s]["ok"]; FA += r["strategies"][s]["faults"]
                M[app][net][s] = dict(lat=np.concatenate(L), en=np.concatenate(E),
                                      up=np.concatenate(U).astype(float), down=np.concatenate(D).astype(float),
                                      rtt=np.concatenate(R).astype(float), t_plan=np.concatenate(TP),
                                      ok=OK, n=sum(len(r["exec"]) for r in rs), faults=FA)
            ex = np.concatenate([r["exec"] for r in rs])
            M[app][net]["Local"] = dict(lat=DEV * ex, en=P_CPU * DEV * ex)
    return M


METRICS = [("up", "Uplink MB/call", 1e-6), ("down", "Downlink MB/call", 1e-6),
           ("lat", "Mean latency ms", 1e3), ("p95", "p95 latency ms", 1e3), ("en", "Energy mJ/call", 1e3)]


def val(d, m):
    if m == "p95":
        return np.percentile(d["lat"], 95)
    return d[m].mean()


def main(tag="main"):
    runs = load(tag)
    apps_ = list(runs)
    strategies = BASE + ["SAF"] + ABL
    M = collect(runs, strategies)
    lines = []
    P = lines.append
    nseeds = len(next(iter(runs.values())))
    P(f"# SAF pre-experiment results ({nseeds} seeds x {len(runs[apps_[0]][0]['exec'])} calls per app)\n")

    # ---------------- correctness & overhead
    P("## Correctness (return value + full client-state digest equal to local execution) and analysis overhead\n")
    P("| App | state MB | analysis ms | plan ms/call (mean) | exec ms/call | " +
      " | ".join(f"{s} ok" for s in strategies) + " | SAF faults |")
    P("|" + "---|" * (6 + len(strategies)))
    for a in apps_:
        d = M[a]["WiFi"]
        r0 = runs[a][0]
        P(f"| {a} | {r0['state_mb']:.1f} | {np.mean([r['analysis_ms'] for r in runs[a]]):.1f} | "
          f"{d['SAF']['t_plan'].mean()*1e3:.2f} | {np.mean(np.concatenate([r['exec'] for r in runs[a]]))*1e3:.1f} | " +
          " | ".join(f"{d[s]['ok']}/{d[s]['n']}" for s in strategies) + f" | {d['SAF']['faults']} |")
    P("")

    # ---------------- footprint motivation
    P("## Motivation: how much of the shipped state is actually needed\n")
    P("| App | Full up MB/call | footprint MB/call (SAF-noCache) | footprint % | SAF up MB/call | SAF % of Full |")
    P("|---|---|---|---|---|---|")
    for a in apps_:
        d = M[a]["WiFi"]
        f, fp, sa = d["Full"]["up"].mean(), d["SAF-noCache"]["up"].mean(), d["SAF"]["up"].mean()
        P(f"| {a} | {f/1e6:.2f} | {fp/1e6:.3f} | {100*fp/f:.1f}% | {sa/1e6:.3f} | {100*sa/f:.2f}% |")
    P("")

    # ---------------- main tables
    win_cells, tot_cells, strict = 0, 0, 0
    lose = []
    for net in NETS:
        P(f"## Network profile: {net} (up {NETS[net][0]} Mbps / down {NETS[net][1]} Mbps / RTT {NETS[net][2]*1e3:.0f} ms)\n")
        for m, label, sc in METRICS:
            P(f"**{label}**\n")
            cols = (["Local"] if m in ("lat", "p95", "en") else []) + BASE + ["SAF"]
            P("| App | " + " | ".join(cols) + " | SAF vs best baseline |")
            P("|" + "---|" * (len(cols) + 2))
            for a in apps_:
                d = M[a][net]
                vals = {s: val(d[s], m) for s in cols}
                best_b = min(vals[s] for s in BASE)
                bname = min(BASE, key=lambda s: vals[s])
                sv = vals["SAF"]
                rel = (best_b - sv) / best_b * 100 if best_b > 0 else 0.0
                tot_cells += 1
                tol = 1e-9 + 0.005 * best_b
                if sv <= best_b + tol:
                    win_cells += 1
                    if sv < best_b - tol:
                        strict += 1
                else:
                    lose.append((net, m, a, bname, rel))
                cells = []
                for s in cols:
                    v = vals[s] * sc
                    txt = f"{v:.3f}" if v < 10 else f"{v:.1f}"
                    if s == "SAF":
                        txt = f"**{txt}**"
                    cells.append(txt)
                P(f"| {a} | " + " | ".join(cells) + f" | {rel:+.1f}% vs {bname} |")
            P("")
    P(f"## Dominance summary\n")
    P(f"SAF is best or tied-best (within 0.5%) in **{win_cells}/{tot_cells}** (app x network x metric) cells; "
      f"strictly best in {strict}/{tot_cells}.\n")
    if lose:
        P("Cells where a baseline is better by more than 0.5%:\n")
        for x in lose:
            P(f"- {x[0]} / {x[1]} / {x[2]}: best baseline {x[3]}, SAF {x[4]:+.2f}%")
        P("")

    # ---------------- statistics (paired per call)
    P("## Paired statistics on per-call latency and energy (LTE): one-sided Wilcoxon signed-rank (SAF < baseline), Vargha-Delaney A12\n")
    P("| App | " + " | ".join(f"{b} p / A12" for b in BASE) + " |")
    P("|" + "---|" * (len(BASE) + 1))
    for a in apps_:
        d = M[a]["LTE"]
        cells = []
        for b in BASE:
            x, y = d["SAF"]["lat"], d[b]["lat"]
            diff = y - x
            if np.allclose(diff, 0, atol=1e-6):
                cells.append("tie")
                continue
            try:
                p = wilcoxon(x, y, alternative="less", zero_method="zsplit").pvalue
            except ValueError:
                p = float("nan")
            cells.append(f"{p:.1e} / {a12(x, y):.2f}")
        P(f"| {a} | " + " | ".join(cells) + " |")
    P("")

    # ---------------- cold start vs steady state
    P("## Cold start (first call) vs steady state (calls 2..N), LTE latency ms\n")
    P("| App | " + " | ".join(f"{s} cold / steady" for s in BASE + ['SAF']) + " |")
    P("|" + "---|" * (len(BASE) + 2))
    for a in apps_:
        n = len(runs[a][0]["exec"])
        cells = []
        for s in BASE + ["SAF"]:
            lat = M[a]["LTE"][s]["lat"].reshape(-1, n)
            cells.append(f"{lat[:, 0].mean()*1e3:.0f} / {lat[:, 1:].mean()*1e3:.0f}")
        P(f"| {a} | " + " | ".join(cells) + " |")
    P("")

    # ---------------- ablation
    P("## Ablation (LTE): mean uplink MB / downlink MB / mean latency ms\n")
    P("| App | SAF | " + " | ".join(ABL) + " |")
    P("|" + "---|" * (len(ABL) + 2))
    for a in apps_:
        d = M[a]["LTE"]
        cells = [f"{d[s]['up'].mean()/1e6:.3f} / {d[s]['down'].mean()/1e6:.3f} / {d[s]['lat'].mean()*1e3:.0f}"
                 for s in ["SAF"] + ABL]
        P(f"| {a} | " + " | ".join(cells) + " |")
    P("")

    # ---------------- geometric-mean reductions
    P("## Geometric-mean reduction of SAF vs each baseline over the 8 partial-footprint apps\n")
    P("| Network | Metric | " + " | ".join(BASE) + " |")
    P("|---|---|" + "---|" * len(BASE))
    sel = [a for a in apps_ if a not in CONTROL]
    for net in NETS:
        for m, label, _ in METRICS:
            cells = []
            for b in BASE:
                r = [val(M[a][net]["SAF"], m) / max(val(M[a][net][b], m), 1e-12) for a in sel
                     if val(M[a][net][b], m) > 0]
                rr = [x for x in r if x > 0]
                g = np.exp(np.mean(np.log(rr))) if rr else float("nan")
                cells.append(f"{(1-g)*100:.1f}%")
            P(f"| {net} | {label} | " + " | ".join(cells) + " |")
    P("")
    open(f"results/summary_{tag}.md", "w", encoding="utf-8").write("\n".join(lines))
    print("\n".join(lines[:60]))
    return M, runs


def figures(M, runs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    apps_ = list(runs)
    cols = BASE + ["SAF"]
    colors = ["#8c8c8c", "#b07aa1", "#4e79a7", "#76b7b2", "#f28e2b", "#e15759"]
    # Fig 1: uplink+downlink bytes per call (log), WiFi
    fig, ax = plt.subplots(figsize=(11, 3.6))
    w = 0.13
    x = np.arange(len(apps_))
    for i, s in enumerate(cols):
        v = [(M[a]["WiFi"][s]["up"].mean() + M[a]["WiFi"][s]["down"].mean()) / 1e6 for a in apps_]
        ax.bar(x + (i - 2.5) * w, v, w, label=s, color=colors[i])
    ax.set_yscale("log"); ax.set_ylabel("MB transferred / call (up+down)")
    ax.set_xticks(x); ax.set_xticklabels(apps_, rotation=20, fontsize=8)
    ax.legend(ncol=6, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.15))
    fig.tight_layout(); fig.savefig("figs/fig1_bytes.png", dpi=180); plt.close(fig)
    # Fig 2: mean latency normalised to Full, per network
    fig, axs = plt.subplots(2, 2, figsize=(11, 6.4), sharey=True)
    axs = axs.ravel()
    for k, net in enumerate(NETS):
        ax = axs[k]
        for i, s in enumerate(cols):
            v = [M[a][net][s]["lat"].mean() / M[a][net]["Full"]["lat"].mean() for a in apps_]
            ax.bar(x + (i - 2.5) * w, v, w, label=s, color=colors[i])
        ax.set_yscale("log"); ax.set_title(net, fontsize=9)
        ax.set_xticks(x); ax.set_xticklabels([a[:6] for a in apps_], rotation=60, fontsize=7)
    axs[0].set_ylabel("mean latency / Full"); axs[2].set_ylabel("mean latency / Full")
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, ncol=6, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.95)); fig.savefig("figs/fig2_latency.png", dpi=180); plt.close(fig)
    # Fig 3: per-call latency trace for two apps on LTE
    fig, axs = plt.subplots(1, 3, figsize=(12, 3.2))
    for ax, a in zip(axs, ["KalmanTracker", "IntentAssistant", "TileEnhancer"]):
        n = len(runs[a][0]["exec"])
        for i, s in enumerate(cols):
            lat = M[a]["LTE"][s]["lat"].reshape(-1, n).mean(0)
            ax.plot(np.arange(1, n + 1), lat * 1e3, label=s, color=colors[i], lw=1.4)
        ax.set_yscale("log"); ax.set_title(f"{a} (LTE)", fontsize=9); ax.set_xlabel("call #")
    axs[0].set_ylabel("latency ms"); axs[0].legend(fontsize=7, frameon=False)
    fig.tight_layout(); fig.savefig("figs/fig3_trace.png", dpi=180); plt.close(fig)
    # Fig 4: energy vs bandwidth sweep (uplink) for SAF and baselines, averaged over partial apps
    sel = [a for a in apps_ if a not in CONTROL]
    bws = [1, 2, 5, 10, 20, 50, 100, 200]
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    for i, s in enumerate(cols):
        ys = []
        for bw in bws:
            NETS["_sweep"] = (bw, 4 * bw, 0.03)
            g = np.exp(np.mean([np.log(np.mean(np.concatenate([model(r, s, "_sweep")[1] for r in runs[a]])) /
                                       np.mean(np.concatenate([model(r, "Full", "_sweep")[1] for r in runs[a]])))
                                for a in sel]))
            ys.append(g)
        ax.plot(bws, ys, marker="o", ms=3, label=s, color=colors[i])
    NETS.pop("_sweep", None)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("uplink Mbps (downlink = 4x, RTT 30 ms)")
    ax.set_ylabel("energy / Full (geo-mean, 8 apps)"); ax.legend(fontsize=7, frameon=False)
    fig.tight_layout(); fig.savefig("figs/fig4_energy_sweep.png", dpi=180); plt.close(fig)


if __name__ == "__main__":
    tag = sys.argv[1] if len(sys.argv) > 1 else "main"
    M, runs = main(tag)
    figures(M, runs)
