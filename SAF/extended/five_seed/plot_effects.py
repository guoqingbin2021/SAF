"""Draw within-seed latency contrasts from the verified five-seed session metrics."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "TOSEM_Overleaf_v2" / "figues" / "five_seed_effects.pdf"
BASE = ("Full", "FieldPrune", "Delta", "FieldDelta", "Lazy")
APPS = ("RoiDetector", "KalmanTracker", "SensorAnomaly", "ARMap", "Planner",
        "TileEnhancer", "IntentAssistant", "OnlineLearner", "KeywordSpotter", "HARClassifier")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=HERE / "session_metrics.csv")
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    with args.input.open(encoding="utf8",newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["network"] == "LTE"]
    index = {(r["workload"],int(r["seed"]),r["strategy"]):float(r["mean_latency_ms"]) for r in rows}
    plt.rcParams.update({"font.family":"sans-serif","font.sans-serif":["DejaVu Sans","Arial"],
                         "font.size":8.4,"pdf.fonttype":42,"svg.fonttype":"none",
                         "axes.edgecolor":"#59666D","axes.spines.top":False,"axes.spines.right":False,
                         "axes.linewidth":.6,"xtick.major.width":.6})
    fig, ax = plt.subplots(figsize=(6.15, 3.32))
    fig.subplots_adjust(left=.205,right=.985,bottom=.16,top=.866)
    ax.axvspan(-3,0,color="#F2F0ED",zorder=0)
    ax.axhspan(7.5,9.5,color="#EFF2F2",zorder=0)
    ax.axvline(0,color="#627179",lw=.65)
    for i,app in enumerate(APPS):
        if i:
            ax.axhline(i-.5,color="#DDE3E4",lw=.38,zorder=0)
        for s,offset in enumerate(np.linspace(-.29,.29,5)):
            ref = min(index[app,s,b] for b in BASE)
            default,eager = [100*(1-index[app,s,m]/ref) for m in ("SAF","SAF-noDefer")]
            level = i+offset
            ax.plot([eager,default],[level,level],color="#ACB9BF",lw=.6,zorder=1)
            ax.plot(default,level,marker="o",ls="none",mfc="white",mec="#15586D",mew=.7,ms=3.1,zorder=3)
            ax.plot(eager,level,marker="|",ls="none",color="#A95417",mew=.8,ms=2.6,zorder=4)
    ax.set_xlim(-3,95)
    ax.set_ylim(9.55,-.55)
    ax.set_yticks(np.arange(len(APPS)),APPS)
    ax.tick_params(axis="y",length=0,pad=4)
    ax.spines["left"].set_visible(False)
    ax.set_xticks([0,20,40,60,80])
    ax.set_axisbelow(True)
    ax.grid(axis="x",lw=.5,color="#DADEE1")
    ax.set_xlabel("Reduction in modeled mean LTE latency vs. fastest baseline (%)")
    handles = [Line2D([],[],marker="o",ms=4,ls="none",mfc="white",mec="#15586D",label="Default SAF"),
               Line2D([],[],marker="|",ms=6,ls="none",color="#A95417",label="Eager write-back")]
    ax.legend(handles=handles,loc="lower left",bbox_to_anchor=(0,1.001),borderaxespad=0,
              frameon=False,ncol=2,handlelength=1,columnspacing=2.2)
    args.output.parent.mkdir(exist_ok=True,parents=True)
    fig.savefig(args.output)
    plt.close(fig)


if __name__=="__main__":
    main()
