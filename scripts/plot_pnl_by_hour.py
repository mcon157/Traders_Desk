# Total P&L by the hour a trade was entered (all sources). Blue = net gain, red = net loss.
# Input:  data/figures/pnl_by_hour.csv   columns: entry_hour, total_pnl, trades, color
# Output: reports/figures/pnl_by_hour.png

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
IN_CSV = ROOT / "data" / "figures" / "pnl_by_hour.csv"
OUT_PNG = ROOT / "reports" / "figures" / "pnl_by_hour.png"
OUT_PNG.parent.mkdir(parents=True, exist_ok=True)

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

data = pd.read_csv(IN_CSV)

fig, ax = plt.subplots(
    figsize=(7.5, 3.0),
    dpi=200,
)

ax.bar(
    data["entry_hour"].astype(str) + ":00",
    data["total_pnl"],
    width=0.6,
    color=data["color"],
    edgecolor="white",
    linewidth=1,
)

for i, row in data.iterrows():
    ax.annotate(
        f"n={row['trades']}",
        xy=(i, row["total_pnl"]),
        xytext=(0, 3 if row["total_pnl"] >= 0 else -10),
        textcoords="offset points",
        ha="center",
        fontsize=7.5,
        color=TEXT_2,
    )

ax.axhline(
    0,
    color=TEXT_2,
    linewidth=0.8,
)
ax.set_xlabel(
    "Entry hour (ET)",
    fontsize=9,
    color=TEXT,
)
ax.set_ylabel(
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
    axis="y",
    color=GRID,
    linewidth=0.6,
)
ax.set_axisbelow(True)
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
