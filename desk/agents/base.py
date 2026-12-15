"""Agent interface.

An agent looks at data and *proposes* OrderTickets, each with a DecisionRecord that explains
itself in words and numbers. Agents never place orders: tickets go through the risk gate, then
approval, then a broker. An agent also returns its scan table (every candidate it looked at
and why it was taken or passed), which the reports use to show the decision, not just the trade.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd

from ..models import OrderTicket
from ..risk import DeskState, RiskLimits


@dataclass
class AgentContext:
    bars: dict[str, pd.DataFrame]   # 1-min bars per symbol, history + the current session
    session_date: date
    now: datetime                    # decision time; agents must not look at bars at/after this
    state: DeskState
    limits: RiskLimits
    mode: str = "paper"


class Agent:
    name = "base"

    def __init__(self, params: dict | None = None):
        self.params = params or {}

    def propose(self, ctx: AgentContext) -> tuple[list[OrderTicket], pd.DataFrame]:
        raise NotImplementedError
