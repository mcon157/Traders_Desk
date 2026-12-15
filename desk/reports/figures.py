"""Write one CSV per figure into data/figures/, then run the plotting scripts in scripts/.

The plotting scripts are deliberately plain (no functions, one matplotlib argument per line)
so they are easy to edit by hand. Each reads exactly one CSV written here.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd

from ..analysis.metrics import equity_curve

# Categorical slots, fixed order (validated palette; colorblind-safe for up to 3 series together).
# "human" always takes slot 1, agents take the next slots in name order, so a source keeps its color.
SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
GAIN, LOSS = "#257de0", "#ec4647"   # diverging poles for win/loss polarity


def source_colors(sources) -> dict:
    srcs = sorted(set(sources), key=lambda s: (s != "human", s))
    return {s: SLOTS[i % len(SLOTS)] for i, s in enumerate(srcs)}


def write_figure_data(trades: pd.DataFrame, fig_dir, bars: dict | None = None, tickets: dict | None = None) -> list[str]:
    d = Path(fig_dir)
    d.mkdir(parents=True, exist_ok=True)
    written = []
    if trades.empty:
        return written
    colors = source_colors(trades["source"])

    eq = equity_curve(trades)
    eq["color"] = eq["source"].map(colors)
    eq.to_csv(d / "equity_curve.csv", index=False)
    written.append("equity_curve")

    r = trades[["trade_id", "source", "symbol", "exit_time", "pnl", "r_multiple"]].copy()
    r["outcome_color"] = [GAIN if x > 0 else LOSS for x in r["pnl"]]
    r.to_csv(d / "r_multiples.csv", index=False)
    written.append("r_multiples")

    by_src = trades.groupby("source").agg(total_pnl=("pnl", "sum"), trades=("pnl", "size")).reset_index()
    by_src["color"] = by_src["source"].map(colors)
    by_src.to_csv(d / "pnl_by_source.csv", index=False)
    written.append("pnl_by_source")

    t = trades.copy()
    et = pd.to_datetime(t["entry_time"])
    t = t[(et.dt.hour != 0) | (et.dt.minute != 0)].copy()  # imported Robinhood CSV fills have dates only
    t["entry_hour"] = pd.to_datetime(t["entry_time"]).dt.hour
    if not t.empty:
        by_hour = t.groupby("entry_hour").agg(total_pnl=("pnl", "sum"), trades=("pnl", "size")).reset_index()
        by_hour["color"] = [GAIN if x > 0 else LOSS for x in by_hour["total_pnl"]]
        by_hour.to_csv(d / "pnl_by_hour.csv", index=False)
        written.append("pnl_by_hour")

    if bars and tickets:
        for tr in trades.itertuples():
            tk = tickets.get(tr.ticket_id)
            if tk is None or tr.symbol not in bars:
                continue
            t0, t1 = pd.Timestamp(tr.entry_time), pd.Timestamp(tr.exit_time)
            b = bars[tr.symbol]
            if tk.asset_type == "crypto":      # 24/7: show the trade plus some context either side
                pad = max((t1 - t0) * 0.5, pd.Timedelta(hours=2))
                b = b[(b.index >= t0 - pad) & (b.index <= t1 + pad)]
            else:
                b = b[b.index.date == t0.date()]
            if b.empty:
                continue
            out = pd.DataFrame({"timestamp": b.index, "close": b["close"].to_numpy()})
            et, xt = pd.Timestamp(tr.entry_time), pd.Timestamp(tr.exit_time)
            if tk.asset_type == "option":   # chart the underlying with the stock-level plan
                out["entry_price"] = tk.decision.signals.get("spot", float("nan"))
                out["stop_price"] = tk.exits.get("underlying_stop", float("nan"))
                out["target_price"] = tk.exits.get("underlying_target", float("nan"))
                out["fill_entry"] = float(b["close"].asof(et))
                out["fill_exit"] = float(b["close"].asof(xt))
                label = f"{tr.trade_id}  {tk.contract} (underlying shown)  P&L ${tr.pnl:,.2f}"
            else:
                out["entry_price"] = tk.entry_price
                out["stop_price"] = tk.stop_price
                out["target_price"] = tk.target_price if tk.target_price is not None else float("nan")
                out["fill_entry"] = tr.entry_price
                out["fill_exit"] = tr.exit_price
                label = f"{tr.trade_id}  {tr.symbol}  {tr.source}  {tr.direction}  P&L ${tr.pnl:,.2f}"
            out["entry_time"] = et
            out["exit_time"] = xt
            out["title"] = label
            out.to_csv(d / f"trade_{tr.trade_id}.csv", index=False)
            written.append(f"trade_{tr.trade_id}")
    return written


def run_plot_scripts(root, names: list[str]) -> None:
    """Run scripts/plot_<name>.py for each figure CSV (trade_* use plot_trade.py <id>)."""
    root = Path(root)
    for name in names:
        if name.startswith("trade_"):
            cmd = [sys.executable, str(root / "scripts" / "plot_trade.py"), name.removeprefix("trade_")]
        else:
            cmd = [sys.executable, str(root / "scripts" / f"plot_{name}.py")]
        subprocess.run(cmd, cwd=root, check=True)
