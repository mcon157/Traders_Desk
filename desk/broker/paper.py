"""Paper broker: fills tickets against 1-minute bars.

Conservative rules, so paper results flatter you less than reality would:
- stop entries fill at the trigger price, or the bar's open if it gapped past it, plus slippage
- if the stop and the target are both inside one bar, the stop is assumed to hit first
- on the entry bar itself, a stop inside the bar's range counts as hit
- anything still open is flattened at the last bar's close (day trades only)
"""

from __future__ import annotations

import pandas as pd

from ..models import Fill, OrderTicket


class PaperBroker:
    def __init__(self, slippage_bps: float = 5.0):
        self.slip = slippage_bps / 1e4

    def _adj(self, px: float, buying: bool) -> float:
        return round(px * (1 + self.slip) if buying else px * (1 - self.slip), 4)

    def simulate(self, t: OrderTicket, bars: pd.DataFrame) -> list[Fill]:
        """bars: the ticket's session, 1-min, DatetimeIndex, columns open/high/low/close."""
        start = pd.Timestamp(t.created_at)
        b = bars[bars.index >= start]
        if b.empty:
            return []
        long = t.is_long
        open_side, close_side = ("buy", "sell") if long else ("sell_short", "buy_to_cover")

        def fill(ts, side, px, note):
            return Fill(symbol=t.symbol, side=side, qty=t.qty, price=px, time=ts.isoformat(),
                        source=t.source, broker="paper", ticket_id=t.id, note=note)

        fills: list[Fill] = []
        entered = False
        for ts, bar in b.iterrows():
            entry_bar = False
            if not entered:
                e = t.entry_price
                if t.entry_type == "market":
                    hit, px = True, bar.open
                elif t.entry_type == "stop":
                    hit = bar.high >= e if long else bar.low <= e
                    px = max(e, bar.open) if long else min(e, bar.open)
                elif t.entry_type == "limit":
                    hit = bar.low <= e if long else bar.high >= e
                    px = min(e, bar.open) if long else max(e, bar.open)
                else:
                    raise ValueError(f"unknown entry_type {t.entry_type}")
                if not hit:
                    continue
                fills.append(fill(ts, open_side, self._adj(px, long), "entry"))
                entered = True
                entry_bar = True

            s, g = t.stop_price, t.target_price
            stop_hit = bar.low <= s if long else bar.high >= s
            tgt_hit = g is not None and (bar.high >= g if long else bar.low <= g)
            if stop_hit:
                px = s if entry_bar else (min(s, bar.open) if long else max(s, bar.open))
                fills.append(fill(ts, close_side, self._adj(px, not long), "stop"))
                return fills
            if tgt_hit and not entry_bar:
                fills.append(fill(ts, close_side, self._adj(g, not long), "target"))
                return fills

        if entered:
            last_ts = b.index[-1]
            fills.append(fill(last_ts, close_side, self._adj(b.iloc[-1].close, not long), "close"))
        return fills
