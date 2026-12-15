"""Import your own trades from Robinhood's Account activity report (CSV).

In the app or website: Account -> Reports and statements -> Account activity report ->
Generate new report, then download the CSV. Expected columns:
    Activity Date, Process Date, Settle Date, Instrument, Description, Trans Code, Quantity, Price, Amount

Notes
- The report carries dates, not times. Round trips still pair up correctly (rows keep the report's
  order within a day), but hour-of-day statistics need timestamps: pull those from the Robinhood
  Trading MCP (get_equity_orders / get_pnl_trade_history) instead.
- Check the column names against your own export the first time; brokers change formats.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter

import pandas as pd

from ..models import Fill, OrderTicket

REQUIRED = ["Activity Date", "Instrument", "Description", "Trans Code", "Quantity", "Price"]
EQUITY = {"BUY": "buy", "SELL": "sell"}
OPTION = {"BTO": "BTO", "STC": "STC", "STO": "STO", "BTC": "BTC"}


def _money(x) -> float:
    s = str(x).strip()
    if s in ("", "nan"):
        return 0.0
    neg = s.startswith("(") and s.endswith(")")
    s = re.sub(r"[^0-9.\-]", "", s)
    v = float(s) if s else 0.0
    return -v if neg else v


def _qty(x) -> float:
    s = re.sub(r"[^0-9.\-]", "", str(x))
    return float(s) if s else 0.0


def parse_activity_csv(path, source: str = "human") -> list[Fill]:
    df = pd.read_csv(path, dtype=str, on_bad_lines="skip")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"not a Robinhood activity report? missing columns: {missing}")
    df = df.dropna(subset=["Trans Code", "Activity Date"])
    df = df.iloc[::-1].reset_index(drop=True)  # report is newest-first; make it chronological

    seen = Counter()
    fills = []
    for _, r in df.iterrows():
        code = str(r["Trans Code"]).strip().upper()
        if code in EQUITY:
            side, asset, contract = EQUITY[code], "equity", ""
        elif code in OPTION:
            side, asset, contract = OPTION[code], "option", str(r["Description"]).strip()
        else:
            continue  # dividends, transfers, fees, etc.
        day = pd.to_datetime(r["Activity Date"]).date().isoformat()
        sym = str(r["Instrument"]).strip().upper()
        qty, price = _qty(r["Quantity"]), _money(r["Price"])
        key = (day, sym, contract, code, qty, price)
        seen[key] += 1
        fid = "rh_" + hashlib.sha1(repr((key, seen[key])).encode()).hexdigest()[:14]
        fills.append(Fill(symbol=sym, side=side, qty=qty, price=price, time=f"{day}T00:00:00",
                          source=source, broker="import", asset_type=asset, contract=contract,
                          note="import", fill_id=fid))
    return fills


def link_plans(fills: list[Fill], plans: list[OrderTicket]) -> int:
    """Attach your pre-trade plans (human tickets) to the first opening fill of the same
    symbol on the same day, so your trades get R-multiples and decision records too."""
    linked = 0
    for t in plans:
        day = t.created_at[:10]
        opening = "buy" if t.is_long else "sell_short"
        for f in fills:
            if f.symbol == t.symbol and f.time[:10] == day and f.side == opening and not f.ticket_id:
                f.ticket_id = t.id
                linked += 1
                break
    return linked
