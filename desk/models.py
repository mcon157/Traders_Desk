"""Core records: a DecisionRecord explains *why*, an OrderTicket says *what*, a Fill says *what happened*.

Every trade on the desk, yours or an agent's, should carry a DecisionRecord. That is what the
Markdown/PDF reports are built from, so a trade can be read back later as an argument, not just a P&L line.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Optional


def new_id(prefix: str) -> str:
    return f"{prefix}_{datetime.now().strftime('%Y%m%d-%H%M%S')}_{uuid.uuid4().hex[:6]}"


@dataclass
class DecisionRecord:
    setup: str                                  # e.g. "ORB-5m", "VWAP reclaim", "news momentum"
    thesis: str                                 # why this trade, in plain words
    signals: dict = field(default_factory=dict)  # the numbers the decision used
    invalidation: str = ""                      # what proves the idea wrong (why the stop is where it is)
    targets: str = ""                           # where/why profit is taken
    alternatives: str = ""                      # what else was considered and rejected
    risks: list = field(default_factory=list)   # known risks: earnings, offering, halt, macro event...
    confidence: Optional[float] = None          # 0-1, only if the decider actually rates itself
    review: str = ""                            # second opinion (LLM reviewer or you)
    postmortem: str = ""                        # filled in after the trade closes


@dataclass
class OrderTicket:
    """An entry order with its bracket. Exits (stop/target/close) are handled by the broker layer."""

    symbol: str                # equities/crypto: the instrument; options: the underlying
    side: str                  # "buy" (open long) or "sell_short" (open short)
    qty: float                 # shares, coins (fractional) or contracts
    entry_type: str            # "market" | "limit" | "stop"
    entry_price: float
    stop_price: float
    target_price: Optional[float]
    source: str                # "human" or the agent's name
    decision: DecisionRecord
    mode: str = "paper"        # "paper" | "live"
    time_in_force: str = "day"
    id: str = field(default_factory=lambda: new_id("tkt"))
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    status: str = "proposed"   # proposed -> blocked | pending -> approved | declined -> queued -> filled | expired
    risk_notes: list = field(default_factory=list)
    asset_type: str = "equity" # equity | option | crypto
    contract: str = ""         # options: e.g. "MP 2026-12-11 P 60"
    multiplier: int = 1        # 100 for US equity options
    book: str = "equities"     # which bankroll this trade draws on (config: books)
    exits: dict = field(default_factory=dict)  # extra exit rules: trail_atr, max_hold_min, underlying levels...

    @property
    def is_long(self) -> bool:
        return self.side == "buy"

    @property
    def risk_per_share(self) -> float:
        """Risk per unit of price (per share, coin, or per option premium point)."""
        return abs(self.entry_price - self.stop_price)

    @property
    def risk_dollars(self) -> float:
        return self.risk_per_share * self.qty * self.multiplier

    @property
    def notional(self) -> float:
        return self.entry_price * self.qty * self.multiplier

    @property
    def reward_risk(self) -> Optional[float]:
        if self.target_price is None or self.risk_per_share == 0:
            return None
        return abs(self.target_price - self.entry_price) / self.risk_per_share

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "OrderTicket":
        d = dict(d)
        d["decision"] = DecisionRecord(**d["decision"])
        return cls(**d)


@dataclass
class Fill:
    symbol: str
    side: str                  # buy | sell | sell_short | buy_to_cover | BTO | STC | STO | BTC
    qty: float
    price: float
    time: str                  # ISO timestamp (date only if the source has no time)
    source: str                # "human" or agent name
    broker: str                # "paper" | "robinhood" | "import"
    ticket_id: str = ""
    asset_type: str = "equity"  # equity | option
    contract: str = ""         # option description, blank for equities
    fees: float = 0.0
    note: str = ""             # entry | stop | target | close | trail | time | import
    book: str = ""
    fill_id: str = field(default_factory=lambda: new_id("fill"))

    def to_dict(self) -> dict:
        return asdict(self)
