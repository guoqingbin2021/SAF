"""Draw the two public-kernel demand replays from the recorded native policy counters."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.ticker import PercentFormatter
import numpy as np


HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
OUT = HERE.parents[2] / "TOSEM_Overleaf_v2" / "figues"
POLICIES = ["FIFO", "LRU", "CLOCK", "LFU", "ARC", "SIEVE", "3L", "S4FIFO"]
LABELS = ["FIFO", "LRU", "CLOCK", "LFU", "ARC", "SIEVE", "3L-Cache", "S4-FIFO"]
CAPACITIES = [4, 16, 32]


def main():
    with (STUDY / "realworld/cache_policies/policy_ranks.csv").open(newline="") as source:
        values = {(r["dataset"], r["policy"], int(r["capacity_pages"])):100*float(r["mean_miss_ratio"])
                  for r in csv.DictReader(source)}
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8.8,"pdf.fonttype":42})
    palette = LinearSegmentedColormap.from_list("miss_fraction",
        ["#237d6b", "#a2caa4", "#f2e9af", "#e4a66f", "#a9493c"])
    fig, axes = plt.subplots(1,2,figsize=(6.15,3.22),sharey=True)
    fig.subplots_adjust(left=.16,right=.85,bottom=.16,top=.87,wspace=.14)
    norm = Normalize(0,100)
    for ax,dataset,title in zip(axes,["optdigits","bikeshare"],["(a) Digit search","(b) Rental demand"]):
        grid=np.array([[values[dataset,policy,capacity] for capacity in CAPACITIES] for policy in POLICIES])
        colors=ax.pcolormesh(np.arange(4)-.5,np.arange(9)-.5,grid,cmap=palette,norm=norm,
                             shading="flat",edgecolors="face",linewidth=.1,rasterized=False)
        ax.set_ylim(7.5,-.5)
        ax.set(xticks=range(3),xticklabels=CAPACITIES,yticks=range(8),yticklabels=LABELS,
               xlabel="Capacity (4 KiB pages)",title=title)
        ax.tick_params(length=0,pad=4)
        ax.axhline(4.5,color="white",linewidth=1.65)
        for (row,col),value in np.ndenumerate(grid):
            rgb=np.asarray(palette(norm(value))[:3])
            luminance=float(np.dot(rgb, [0.2126,0.7152,0.0722]))
            ax.text(col,row,f"{value:.1f}",ha="center",va="center",
                    fontsize=8.5,color="white" if luminance<.48 else "#162d28")
        for spine in ax.spines.values(): spine.set_visible(False)
    bar=fig.colorbar(colors,cax=fig.add_axes([.882,.20,.022,.60]),ticks=[0,25,50,75,100])
    bar.solids.set_rasterized(False)
    bar.ax.yaxis.set_major_formatter(PercentFormatter(100,decimals=0))
    bar.ax.tick_params(length=2,labelsize=7.7)
    bar.outline.set_linewidth(.45)
    OUT.mkdir(exist_ok=True,parents=True)
    fig.savefig(OUT/"page_policy_grid.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
