# Total P&L by source (you vs. each agent).
# Input:  data/figures/pnl_by_source.csv   columns: source, total_pnl, trades, color
# Output: reports/figures/pnl_by_source.png

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
IN_CSV = ROOT / "data" / "figures" / "pnl_by_source.csv"
OUT_PNG = ROOT / "reports" / "figures" / "pnl_by_source.png"
OUT_PNG.parent.mkdir(parents=True, exist_ok=True)

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

data = pd.read_csv(IN_CSV)

fig, ax = plt.subplots(
    figsize=(7.5, 0.6 + 0.55 * len(data)),
    dpi=200,
)

ax.barh(
    data["source"],
    data["total_pnl"],
    height=0.55,
    color=data["color"],
    edgecolor="white",
    linewidth=1,
)

for i, row in data.iterrows():
    ax.annotate(
        f"${row['total_pnl']:,.0f}  ({row['trades']} trades)",
        xy=(row["total_pnl"], i),
        xytext=(5 if row["total_pnl"] >= 0 else -5, 0),
        textcoords="offset points",
        ha="left" if row["total_pnl"] >= 0 else "right",
        va="center",
        fontsize=8,
        color=TEXT,
    )

ax.axvline(
    0,
    color=TEXT_2,
    linewidth=0.8,
)
ax.set_xlabel(
    "Total P&L ($)",
    fontsize=9,
    color=TEXT,
)
ax.tick_params(
    axis="both",
    labelsize=8,
    colors=TEXT_2,
)
ax.grid(
    axis="x",
    color=GRID,
    linewidth=0.6,
)
ax.set_axisbelow(True)
ax.margins(x=0.25)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.spines["left"].set_color(GRID)
ax.spines["bottom"].set_color(GRID)
fig.tight_layout()
fig.savefig(
    OUT_PNG,
    bbox_inches="tight",
)
print(f"wrote {OUT_PNG}")
