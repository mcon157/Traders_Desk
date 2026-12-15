# Cumulative P&L per source (you vs. each agent), in exit order.
# Input:  data/figures/equity_curve.csv   columns: exit_time, source, pnl, cum_pnl, color
# Output: reports/figures/equity_curve.png
# Written by `desk analyze` / `desk report`. Edit anything below freely.

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
IN_CSV = ROOT / "data" / "figures" / "equity_curve.csv"
OUT_PNG = ROOT / "reports" / "figures" / "equity_curve.png"
OUT_PNG.parent.mkdir(parents=True, exist_ok=True)

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

data = pd.read_csv(IN_CSV, parse_dates=["exit_time"])

fig, ax = plt.subplots(
    figsize=(7.5, 3.6),
    dpi=200,
)

for source in data["source"].unique():
    sub = data[data["source"] == source]
    ax.step(
        sub["exit_time"],
        sub["cum_pnl"],
        where="post",
        color=sub["color"].iloc[0],
        linewidth=2,
        label=source,
    )
    ax.annotate(
        f"{source}  ${sub['cum_pnl'].iloc[-1]:,.0f}",
        xy=(sub["exit_time"].iloc[-1], sub["cum_pnl"].iloc[-1]),
        xytext=(6, 0),
        textcoords="offset points",
        fontsize=8,
        color=TEXT,
        va="center",
    )

ax.axhline(
    0,
    color=TEXT_2,
    linewidth=0.8,
    linestyle="--",
)
ax.set_ylabel(
    "Cumulative P&L ($)",
    fontsize=9,
    color=TEXT,
)
ax.set_xlabel(
    "Exit time",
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
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.spines["left"].set_color(GRID)
ax.spines["bottom"].set_color(GRID)
ax.legend(
    loc="upper left",
    fontsize=8,
    frameon=False,
)
ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(ax.xaxis.get_major_locator()))
fig.autofmt_xdate()
fig.tight_layout()
fig.savefig(
    OUT_PNG,
    bbox_inches="tight",
)
print(f"wrote {OUT_PNG}")
