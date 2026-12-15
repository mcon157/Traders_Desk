"""The path every proposal takes, shared by the demo, backtests and the 24/7 runner:

    agent ticket -> (options overlay) -> LLM review (optional) -> risk gate -> approval -> paper book
                                                                                     \\-> live: pending for `desk approve`

In paper mode approved tickets go straight into the PaperBook. In live mode nothing is executed
here: the ticket waits for your typed approval, then for the MCP client (see CLAUDE.md).
"""

from __future__ import annotations

import logging
from typing import Callable

import pandas as pd

from .agents.llm_reviewer import review_ticket
from .agents.options_overlay import OptionsOverlay
from .approval import request_approval
from .broker.paper_book import PaperBook
from .journal import Journal
from .models import OrderTicket
from .notify import send
from .risk import DeskState, RiskLimits, check_ticket

log = logging.getLogger("desk")


def gate_and_route(t: OrderTicket, state: DeskState, limits: RiskLimits, journal: Journal, cfg: dict,
                   book: PaperBook | None) -> str:
    """Risk-check, then approve (paper auto) and submit, or leave pending (live). Returns the status."""
    review = review_ticket(t, cfg)
    if review:
        t.decision.review = review
    v = check_ticket(t, state, limits)
    t.risk_notes = v
    t.status = "blocked" if v else "pending"
    journal.save_ticket(t)
    journal.log_event("risk_check", ticket=t.id, passed=not v, violations=v)
    if v:
        log.info("blocked %s %s %s: %s", t.source, t.symbol, t.contract, "; ".join(v))
        return "blocked"
    if t.mode == "live":
        send(cfg, f"Approval needed: {t.side.upper()} {t.qty} {t.contract or t.symbol}",
             f"{t.decision.setup}. Risk ${t.risk_dollars:,.2f}. Run `desk approve` at your terminal.",
             tags="warning", priority="high")
        return "pending"
    if request_approval(t, journal, cfg) and book is not None:
        book.submit(t)
        t.status = "submitted"
        journal.save_ticket(t)
        return "submitted"
    return t.status


def route_equity_ticket(t: OrderTicket, state: DeskState, limits: RiskLimits, journal: Journal, cfg: dict,
                        book: PaperBook | None, chain_fn: Callable | None, vol_fn: Callable | None,
                        spot: float) -> str:
    """Apply the options overlay to an ORB ticket, then gate and route the result."""
    bcfg = cfg["books"]["equities"]
    bearish = not t.is_long
    use_overlay = bcfg.get("options_overlay") and chain_fn is not None and vol_fn is not None
    final = t
    if use_overlay and (bearish or bcfg.get("prefer", "options") == "options"):
        try:
            chain = chain_fn(t.symbol, pd.Timestamp(t.created_at))
            vol = vol_fn(t.symbol, pd.Timestamp(t.created_at))
            opt, table = OptionsOverlay(cfg["agents"].get("options_overlay")).convert(
                t, chain, spot, vol, pd.Timestamp(t.created_at).to_pydatetime(), state, limits)
            if not table.empty:
                journal.save_scan(f"options-{t.symbol}_{t.created_at[:10]}", table)
            if opt is not None:
                journal.log_event("overlay", stock_ticket=t.id, option=opt.contract, ticket=opt.id)
                t.status = "converted"
                t.risk_notes = [f"expressed as option ticket {opt.id}"]
                journal.save_ticket(t)
                final = opt
        except Exception as e:  # no chain, bad data: fall back to the stock idea
            log.warning("options overlay failed for %s: %s", t.symbol, e)
    if final is t and bearish and not limits.allow_short:
        t.status = "blocked"
        t.risk_notes = ["bearish signal and no qualifying put (shorting disabled)"]
        journal.save_ticket(t)
        return "blocked"
    return gate_and_route(final, state, limits, journal, cfg, book)
