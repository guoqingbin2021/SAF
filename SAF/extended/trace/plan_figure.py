"""Draw the worked block-set example in the method section."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[3]
target = root / "TOSEM_Overleaf" / "figues" / "block_example.pdf"
target.parent.mkdir(parents=True, exist_ok=True)
needed = {(r, c) for r in (1, 2) for c in (1, 2, 3, 4)}
stale = {(0, 0), (0, 5), (1, 2), (1, 3), (2, 2), (3, 0)}
sets = [needed, stale, needed & stale]
titles = ["(a) Required by call", "(b) Missing or stale", "(c) Uploaded"]
colors = ["#347aa7", "#da8b28", "#368775"]
plt.rcParams.update({"pdf.fonttype": 42, "font.family": "DejaVu Sans", "font.size": 9})
fig, axes = plt.subplots(1, 3, figsize=(6.3, 1.75), layout="constrained")
for ax, selected, title, color in zip(axes, sets, titles, colors):
    for row in range(4):
        for col in range(6):
            ax.add_patch(Rectangle((col, row), 1, 1, facecolor=color if (row, col) in selected else "white",
                                   edgecolor="#849198", linewidth=0.65))
    ax.set(xlim=(0, 6), ylim=(4, 0), aspect="equal")
    ax.set_axis_off()
    ax.set_title(title, fontsize=10, pad=6)
    ax.text(3, 4.4, f"{len(selected)} blocks", ha="center", va="top", fontsize=9)
fig.savefig(target, bbox_inches="tight", pad_inches=0.05)
plt.close(fig)
