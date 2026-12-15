"""Performance statistics for round-trip trades, split by who made them."""

from __future__ import annotations

import numpy as np
import pandas as pd


def max_drawdown(cum_pnl: pd.Series) -> float:
    """Largest peak-to-trough drop of a cumulative P&L series (a negative number, or 0)."""
    if cum_pnl.empty:
        return 0.0
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum_pnl.to_numpy()]))
    return float((np.concatenate([[0.0], cum_pnl.to_numpy()]) - peak).min())


def summarize(trades: pd.DataFrame) -> dict:
    n = len(trades)
    if n == 0:
        return {"trades": 0}
    pnl = trades["pnl"]
    wins, losses = pnl[pnl > 0], pnl[pnl <= 0]
    gross_win, gross_loss = wins.sum(), -losses.sum()
    r = trades["r_multiple"].dropna()
    return {
        "trades": n,
        "win_rate_pct": round(100 * len(wins) / n, 1),
        "total_pnl": round(pnl.sum(), 2),
        "avg_win": round(wins.mean(), 2) if len(wins) else 0.0,
        "avg_loss": round(losses.mean(), 2) if len(losses) else 0.0,
        "payoff_ratio": round(wins.mean() / -losses.mean(), 2) if len(wins) and len(losses) and losses.mean() < 0 else np.nan,
        "expectancy": round(pnl.mean(), 2),
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else np.nan,
        "expectancy_R": round(r.mean(), 2) if len(r) else np.nan,
        "best": round(pnl.max(), 2),
        "worst": round(pnl.min(), 2),
        "max_drawdown": round(max_drawdown(pnl.cumsum()), 2),
        "avg_hold_min": round(trades["hold_minutes"].mean(), 1),
    }


def summary_table(trades: pd.DataFrame, by: str = "source") -> pd.DataFrame:
    rows = [{by: k, **summarize(g)} for k, g in trades.groupby(by)]
    if trades[by].nunique() > 1:
        rows.append({by: "ALL", **summarize(trades)})
    return pd.DataFrame(rows)


def equity_curve(trades: pd.DataFrame) -> pd.DataFrame:
    """Cumulative P&L per source in exit order, starting from a zero point."""
    out = []
    for src, g in trades.sort_values("exit_time").groupby("source"):
        start = g["entry_time"].min()
        out.append(pd.DataFrame({"exit_time": [start], "source": [src], "pnl": [0.0], "cum_pnl": [0.0]}))
        out.append(pd.DataFrame({"exit_time": g["exit_time"], "source": src, "pnl": g["pnl"], "cum_pnl": g["pnl"].cumsum()}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["exit_time", "source", "pnl", "cum_pnl"])
