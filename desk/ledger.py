"""Book equity with earnings reinvested.

Each book (equities, crypto) starts with config books.<name>.start_equity. Its equity is the start
plus all realized P&L of trades booked to it, so position sizes grow after wins and shrink after
losses automatically: winnings are reinvested, and a drawdown cuts risk instead of doubling down.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from .analysis.roundtrips import build_roundtrips
from .journal import Journal
from .risk import DeskState


def book_trades(journal: Journal, book: str) -> pd.DataFrame:
    tickets = {t.id: t for t in journal.tickets()}
    tr = build_roundtrips(journal.fills(), tickets)
    return tr[tr["book"] == book] if not tr.empty else tr


def book_equity(journal: Journal, cfg: dict, book: str, today: date | None = None) -> dict:
    start = float(cfg["books"][book]["start_equity"])
    tr = book_trades(journal, book)
    realized = float(tr["pnl"].sum()) if not tr.empty else 0.0
    today_pnl = 0.0
    if today is not None and not tr.empty:
        today_pnl = float(tr[pd.to_datetime(tr["exit_time"]).dt.date == today]["pnl"].sum())
    return {"book": book, "start": start, "realized": round(realized, 2), "equity": round(start + realized, 2),
            "realized_today": round(today_pnl, 2), "trades": int(len(tr))}


def book_state(journal: Journal, cfg: dict, book: str, now, open_positions: int = 0,
               open_notional: float = 0.0) -> DeskState:
    e = book_equity(journal, cfg, book, today=pd.Timestamp(now).date())
    return DeskState(equity=e["equity"], buying_power=max(e["equity"] - open_notional, 0.0),
                     realized_pnl_today=e["realized_today"], open_positions=open_positions,
                     now=pd.Timestamp(now).to_pydatetime())
