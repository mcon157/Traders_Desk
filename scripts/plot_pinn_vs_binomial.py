# American put: PINN vs. binomial tree price at tau = T, and the early-exercise boundary.
# Input:  data/figures/pinn_vs_binomial.csv   columns: S, binomial, pinn, payoff
#         data/figures/pinn_boundary.csv      columns: tau, pinn_boundary, binomial_boundary
# Output: reports/figures/pinn_vs_binomial.png
# Run scripts/validate_pinn_american.py first.

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PRICE_CSV = ROOT / "data" / "figures" / "pinn_vs_binomial.csv"
BOUND_CSV = ROOT / "data" / "figures" / "pinn_boundary.csv"
OUT_PNG = ROOT / "reports" / "figures" / "pinn_vs_binomial.png"
OUT_PNG.parent.mkdir(parents=True, exist_ok=True)

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
TREE = "#257de0"
PINN = "#f47230"

price = pd.read_csv(PRICE_CSV)
bound = pd.read_csv(BOUND_CSV)

fig, (ax1, ax2) = plt.subplots(
    1,
    2,
    figsize=(8.5, 3.4),
    dpi=200,
)

ax1.plot(
    price["S"],
    price["binomial"],
    color=TREE,
    linewidth=2,
    label="binomial (N=2000)",
)
ax1.plot(
    price["S"],
    price["pinn"],
    color=PINN,
    linewidth=1.5,
    linestyle="--",
    label="PINN",
)
ax1.plot(
    price["S"],
    price["payoff"],
    color=TEXT_2,
    linewidth=0.8,
    linestyle=":",
    label="payoff (K - S)+",
)
ax1.set_xlabel(
    "S / K",
    fontsize=9,
    color=TEXT,
)
ax1.set_ylabel(
    "Put value / K",
    fontsize=9,
    color=TEXT,
)
ax1.set_title(
    "Price at tau = T",
    fontsize=9,
    color=TEXT,
    loc="left",
)
ax1.legend(
    fontsize=7.5,
    frameon=False,
)

ax2.plot(
    bound["tau"],
    bound["binomial_boundary"],
    color=TREE,
    linewidth=2,
    label="binomial",
)
ax2.plot(
    bound["tau"],
    bound["pinn_boundary"],
    color=PINN,
    linewidth=1.5,
    linestyle="--",
    label="PINN",
)
ax2.set_xlabel(
    "Time to maturity tau (years)",
    fontsize=9,
    color=TEXT,
)
ax2.set_ylabel(
    "Exercise boundary S* / K",
    fontsize=9,
    color=TEXT,
)
ax2.set_title(
    "Early-exercise boundary",
    fontsize=9,
    color=TEXT,
    loc="left",
)
ax2.legend(
    fontsize=7.5,
    frameon=False,
)

for ax in (ax1, ax2):
    ax.tick_params(
        axis="both",
        labelsize=8,
        colors=TEXT_2,
    )
    ax.grid(
        color=GRID,
        linewidth=0.6,
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

fig.tight_layout()
fig.savefig(
    OUT_PNG,
    bbox_inches="tight",
)
print(f"wrote {OUT_PNG}")
