"""The risk gate. Every ticket, human or agent, passes through check_ticket() before approval.

Aggressive strategies need *harder* limits, not softer ones: the limits are what let you keep
playing after a bad streak. All numbers come from config/desk.yaml.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time
from typing import Optional

from .models import OrderTicket


@dataclass
class RiskLimits:
    name: str
    max_risk_per_trade_pct: float
    max_daily_loss_pct: float
    max_open_positions: int
    max_position_pct: float
    min_price: float
    min_reward_risk: float
    no_new_entries_after: str
    require_stop: bool = True
    allow_short: bool = False
    # options: with a small book one contract is a large bet, so options get their own caps
    max_option_risk_pct: float = 10.0       # premium you can lose at the option stop, % of book
    max_option_premium_pct: float = 25.0    # total premium paid, % of book
    min_option_premium: float = 0.10

    @property
    def cutoff(self) -> time:
        h, m = self.no_new_entries_after.split(":")
        return time(int(h), int(m))


@dataclass
class DeskState:
    equity: float
    buying_power: float
    realized_pnl_today: float = 0.0
    open_positions: int = 0
    now: Optional[datetime] = None


def _limits_for(asset_type: str, limits: RiskLimits) -> tuple[float, float]:
    if asset_type == "option":
        return limits.max_option_risk_pct, limits.max_option_premium_pct
    return limits.max_risk_per_trade_pct, limits.max_position_pct


def size_position(entry: float, stop: float, state: DeskState, limits: RiskLimits, multiplier: int = 1,
                  asset_type: str = "equity", fractional: bool = False, decimals: int = 6) -> float:
    """Units such that hitting the stop loses at most the per-trade risk % of the book's equity,
    also capped by the position-size % and by buying power. Whole units unless fractional."""
    rpu = abs(entry - stop) * multiplier
    if rpu <= 0 or entry <= 0:
        return 0
    risk_pct, pos_pct = _limits_for(asset_type, limits)
    cands = [state.equity * risk_pct / 100 / rpu,
             state.equity * pos_pct / 100 / (entry * multiplier),
             state.buying_power / (entry * multiplier)]
    q = max(0.0, min(cands))
    if fractional:
        return math.floor(q * 10**decimals) / 10**decimals
    return int(math.floor(q))


def check_ticket(t: OrderTicket, state: DeskState, limits: RiskLimits) -> list[str]:
    """Return a list of violations. An empty list means the ticket may go to approval."""
    v = []
    if t.side not in ("buy", "sell_short"):
        v.append(f"unknown side {t.side!r} (tickets open positions: 'buy' or 'sell_short')")
    if t.side == "sell_short" and not limits.allow_short:
        v.append("short selling is disabled in this risk profile")
    if limits.require_stop and not t.stop_price:
        v.append("ticket has no stop")
    if t.stop_price:
        if t.is_long and t.stop_price >= t.entry_price:
            v.append("long stop must be below entry")
        if not t.is_long and t.stop_price <= t.entry_price:
            v.append("short stop must be above entry")
    if t.qty <= 0:
        v.append("quantity is zero (stop too wide for the risk budget, or no buying power)")
    if t.asset_type == "option":
        if t.entry_price < limits.min_option_premium:
            v.append(f"premium ${t.entry_price:.2f} below minimum ${limits.min_option_premium:.2f}")
    elif t.entry_price < limits.min_price:
        v.append(f"price ${t.entry_price:.2f} below minimum ${limits.min_price:.2f}")

    risk_pct, pos_pct = _limits_for(t.asset_type, limits)
    max_risk = state.equity * risk_pct / 100
    if t.risk_dollars > max_risk * 1.001:
        v.append(f"risk ${t.risk_dollars:,.2f} exceeds per-trade max ${max_risk:,.2f} ({risk_pct}% of ${state.equity:,.0f})")
    max_notional = state.equity * pos_pct / 100
    if t.notional > max_notional * 1.001:
        v.append(f"position ${t.notional:,.0f} exceeds max ${max_notional:,.0f} ({pos_pct}% of book)")
    if t.notional > state.buying_power * 1.001:
        v.append(f"position ${t.notional:,.0f} exceeds buying power ${state.buying_power:,.0f}")

    daily_floor = -state.equity * limits.max_daily_loss_pct / 100
    if state.realized_pnl_today <= daily_floor:
        v.append(f"daily loss limit hit (realized ${state.realized_pnl_today:,.2f}); desk is done for today")
    if state.open_positions >= limits.max_open_positions:
        v.append(f"already {state.open_positions} open positions (max {limits.max_open_positions})")
    if state.now is not None and state.now.time() > limits.cutoff:
        v.append(f"no new entries after {limits.no_new_entries_after}")
    rr = t.reward_risk
    if rr is not None and rr < limits.min_reward_risk:
        v.append(f"reward:risk {rr:.2f} below minimum {limits.min_reward_risk:.2f}")
    return v
