# One trade's session: price path, the plan's entry/stop/target levels, and the actual fills.
# Usage:  python scripts/plot_trade.py T0003
# Input:  data/figures/trade_T0003.csv
#         columns: timestamp, close, entry_price, stop_price, target_price, entry_time, exit_time,
#                  fill_entry, fill_exit, title
# Output: reports/figures/trade_T0003.png

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

TRADE_ID = sys.argv[1]

ROOT = Path(__file__).resolve().parents[1]
IN_CSV = ROOT / "data" / "figures" / f"trade_{TRADE_ID}.csv"
OUT_PNG = ROOT / "reports" / "figures" / f"trade_{TRADE_ID}.png"
OUT_PNG.parent.mkdir(parents=True, exist_ok=True)

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
PRICE = "#257de0"
STOP = "#ec4647"
TARGET = "#008a17"

data = pd.read_csv(IN_CSV, parse_dates=["timestamp", "entry_time", "exit_time"])

fig, ax = plt.subplots(
    figsize=(7.5, 2.9),
    dpi=200,
)

ax.plot(
    data["timestamp"],
    data["close"],
    color=PRICE,
    linewidth=1.2,
)
ax.axhline(
    data["entry_price"].iloc[0],
    color=TEXT_2,
    linewidth=1,
    linestyle="--",
)
ax.axhline(
    data["stop_price"].iloc[0],
    color=STOP,
    linewidth=1,
)
ax.text(
    data["timestamp"].iloc[-1],
    data["entry_price"].iloc[0],
    " entry",
    fontsize=7.5,
    color=TEXT_2,
    va="bottom",
    ha="right",
)
ax.text(
    data["timestamp"].iloc[-1],
    data["stop_price"].iloc[0],
    " stop",
    fontsize=7.5,
    color=TEXT_2,
    va="top",
    ha="right",
)
if data["target_price"].notna().any():
    ax.axhline(
        data["target_price"].iloc[0],
        color=TARGET,
        linewidth=1,
    )
ax.scatter(
    [data["entry_time"].iloc[0], data["exit_time"].iloc[0]],
    [data["fill_entry"].iloc[0], data["fill_exit"].iloc[0]],
    s=46,
    color=TEXT,
    edgecolor="white",
    linewidth=1.5,
    zorder=5,
)
ax.annotate(
    "in",
    xy=(data["entry_time"].iloc[0], data["fill_entry"].iloc[0]),
    xytext=(-12, 6),
    textcoords="offset points",
    fontsize=7.5,
    color=TEXT,
)
ax.annotate(
    "out",
    xy=(data["exit_time"].iloc[0], data["fill_exit"].iloc[0]),
    xytext=(4, 6),
    textcoords="offset points",
    fontsize=7.5,
    color=TEXT,
)
ax.set_title(
    data["title"].iloc[0],
    fontsize=9,
    color=TEXT,
    loc="left",
)
ax.set_ylabel(
    "Price ($)",
    fontsize=9,
    color=TEXT,
)
ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(ax.xaxis.get_major_locator()))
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
fig.tight_layout()
fig.savefig(
    OUT_PNG,
    bbox_inches="tight",
)
print(f"wrote {OUT_PNG}")
