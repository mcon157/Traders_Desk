# Every closed trade in R (P&L / planned risk), in exit order. Blue = gain, red = loss.
# Input:  data/figures/r_multiples.csv   columns: trade_id, source, symbol, exit_time, pnl, r_multiple, outcome_color
# Output: reports/figures/r_multiples.png
# Trades without a pre-trade plan have no R and are left out of this chart.

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
IN_CSV = ROOT / "data" / "figures" / "r_multiples.csv"
OUT_PNG = ROOT / "reports" / "figures" / "r_multiples.png"
OUT_PNG.parent.mkdir(parents=True, exist_ok=True)

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

data = pd.read_csv(IN_CSV, parse_dates=["exit_time"])
data = data.dropna(subset=["r_multiple"]).sort_values("exit_time").reset_index(drop=True)

fig, ax = plt.subplots(
    figsize=(7.5, 3.2),
    dpi=200,
)

ax.bar(
    data.index,
    data["r_multiple"],
    width=0.7,
    color=data["outcome_color"],
    edgecolor="white",
    linewidth=1,
)

ax.axhline(
    0,
    color=TEXT_2,
    linewidth=0.8,
)
ax.axhline(
    -1,
    color=TEXT_2,
    linewidth=0.8,
    linestyle=":",
)
ax.text(
    len(data) - 0.35,
    -1,
    "planned\nloss (-1R)",
    fontsize=7,
    color=TEXT_2,
    ha="left",
    va="center",
)
ax.set_xlim(
    -0.6,
    len(data) + 1.2,
)
ax.set_xticks(data.index)
ax.set_xticklabels(
    data["symbol"] + "\n" + data["source"],
    fontsize=6.5,
    color=TEXT_2,
    rotation=0,
)
ax.set_ylabel(
    "R-multiple",
    fontsize=9,
    color=TEXT,
)
ax.tick_params(
    axis="y",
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
