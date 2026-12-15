"""Turn fills into round-trip trades, flat to flat.

A trade starts when a position leaves zero and ends when it returns to zero, so scaling in
and out stays one trade. Grouped by (source, instrument), which keeps your trades and each
agent's trades separate even in the same symbol.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..models import OrderTicket

SIGN = {"buy": 1, "sell": -1, "sell_short": -1, "buy_to_cover": 1,
        "BTO": 1, "STC": -1, "STO": -1, "BTC": 1}

COLUMNS = ["trade_id", "book", "source", "symbol", "instrument", "asset_type", "direction", "entry_time",
           "exit_time", "qty", "entry_price", "exit_price", "pnl", "return_pct", "hold_minutes",
           "exit_reason", "ticket_id", "setup", "initial_risk", "r_multiple"]


def build_roundtrips(fills: pd.DataFrame, tickets: dict[str, OrderTicket] | None = None) -> pd.DataFrame:
    if fills is None or fills.empty:
        return pd.DataFrame(columns=COLUMNS)
    f = fills.copy()
    f["time"] = pd.to_datetime(f["time"])
    f["signed"] = f["side"].map(SIGN) * f["qty"].astype(float)
    if f["signed"].isna().any():
        bad = f.loc[f["signed"].isna(), "side"].unique()
        raise ValueError(f"unknown fill sides: {bad}")
    f["mult"] = np.where(f["asset_type"] == "option", 100, 1)
    f["instrument"] = np.where(f["contract"].astype(str) != "", f["contract"], f["symbol"])
    if "book" not in f:
        f["book"] = ""
    f["book"] = f["book"].fillna("")
    f = f.sort_values("time", kind="stable")

    rows = []
    for (source, inst), g in f.groupby(["source", "instrument"], sort=False):
        pos, cur = 0.0, None
        for r in g.itertuples():
            if cur is None:
                cur = {"source": source, "symbol": r.symbol, "instrument": inst, "asset_type": r.asset_type,
                       "dir": 1 if r.signed > 0 else -1, "entry_time": r.time, "ticket_id": r.ticket_id or "",
                       "cash": 0.0, "fees": 0.0, "oq": 0.0, "on": 0.0, "cq": 0.0, "cn": 0.0, "reason": "",
                       "mult": r.mult, "book": r.book}
            cur["cash"] -= r.signed * r.price * r.mult
            cur["fees"] += float(r.fees or 0)
            if np.sign(r.signed) == cur["dir"]:
                cur["oq"] += abs(r.signed)
                cur["on"] += abs(r.signed) * r.price
            else:
                cur["cq"] += abs(r.signed)
                cur["cn"] += abs(r.signed) * r.price
                cur["reason"] = r.note
            if not cur["ticket_id"] and r.ticket_id:
                cur["ticket_id"] = r.ticket_id
            pos += r.signed
            if abs(pos) < 1e-9:
                pnl = cur["cash"] - cur["fees"]
                rows.append({
                    "book": cur["book"], "source": source, "symbol": cur["symbol"], "instrument": inst,
                    "asset_type": cur["asset_type"], "direction": "long" if cur["dir"] > 0 else "short",
                    "entry_time": cur["entry_time"], "exit_time": r.time, "qty": cur["oq"],
                    "entry_price": cur["on"] / cur["oq"], "exit_price": cur["cn"] / cur["cq"],
                    "pnl": round(pnl, 2), "return_pct": round(100 * pnl / (cur["on"] * cur["mult"]), 3),
                    "hold_minutes": (r.time - cur["entry_time"]).total_seconds() / 60,
                    "exit_reason": cur["reason"], "ticket_id": cur["ticket_id"],
                })
                pos, cur = 0.0, None
        # a position still open at the end is not a finished trade; it is left out

    trades = pd.DataFrame(rows, columns=[c for c in COLUMNS if c not in ("trade_id", "setup", "initial_risk", "r_multiple")])
    trades["setup"] = ""
    trades["initial_risk"] = np.nan
    trades["r_multiple"] = np.nan
    if tickets:
        for i, tr in trades.iterrows():
            t = tickets.get(tr["ticket_id"])
            if t is None:
                continue
            mult = 100 if tr["asset_type"] == "option" else 1
            risk = t.risk_per_share * tr["qty"] * mult
            trades.at[i, "setup"] = t.decision.setup
            if not trades.at[i, "book"]:
                trades.at[i, "book"] = t.book
            trades.at[i, "initial_risk"] = round(risk, 2)
            trades.at[i, "r_multiple"] = round(tr["pnl"] / risk, 2) if risk > 0 else np.nan
    trades = trades.sort_values("exit_time", kind="stable").reset_index(drop=True)
    trades.insert(0, "trade_id", [f"T{i + 1:04d}" for i in range(len(trades))])
    return trades[COLUMNS]
