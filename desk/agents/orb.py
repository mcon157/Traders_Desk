"""Opening Range Breakout on Stocks in Play.

Rules follow Zarattini, Barbon & Aziz (2024), "A Profitable Day Trading Strategy for the U.S.
Equity Market" (SSRN 4729284), with long-only as the default because shorting is off:
  1. Opening range (OR) = first N minutes (default 5).
  2. Stocks in play: OR volume / average OR volume over the last 14 sessions ("relative volume").
     Keep price >= $5 and 14-day ATR >= $0.50, rank by relative volume, take the top names.
  3. Direction from the OR candle: bullish -> buy-stop at the OR high; bearish -> sell-short-stop at
     the OR low (skipped when shorting is disabled).
  4. Stop = 10% of the 14-day ATR from entry. Hold to the close (or an optional R target).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..data import atr, daily_bars
from ..models import DecisionRecord, OrderTicket
from ..risk import size_position
from .base import Agent, AgentContext


class ORBAgent(Agent):
    name = "orb-5m"

    def propose(self, ctx: AgentContext):
        p = {
            "opening_range_minutes": 5, "top_n": 5, "min_relative_volume": 1.5, "min_price": 5.0,
            "min_atr": 0.5, "stop_atr_fraction": 0.10, "target_r": None, "lookback_days": 14,
            "bearish": "skip", **self.params,
        }
        n = int(p["opening_range_minutes"])
        self.name = f"orb-{n}m"
        open_ts = pd.Timestamp(ctx.session_date) + pd.Timedelta(hours=9, minutes=30)
        or_end = open_ts + pd.Timedelta(minutes=n)
        if pd.Timestamp(ctx.now) < or_end:
            raise ValueError("decision time is inside the opening range")

        rows = []
        for sym, df in ctx.bars.items():
            hist = df[df.index < open_ts]
            today = df[(df.index >= open_ts) & (df.index < or_end)]   # nothing after the OR is visible
            row = {"symbol": sym, "selected": False, "reason": ""}
            hist_days = sorted(set(hist.index.date))[-p["lookback_days"]:]
            if len(today) < n or len(hist_days) < 5:
                row["reason"] = "not enough data"
                rows.append(row)
                continue
            hist = hist[np.isin(hist.index.date, hist_days)]
            daily = daily_bars(hist)
            a = atr(daily, p["lookback_days"])
            past_or_vol = [g.iloc[:n]["volume"].sum() for _, g in hist.groupby(hist.index.date)]
            or_o, or_h = today["open"].iloc[0], today["high"].max()
            or_l, or_c = today["low"].min(), today["close"].iloc[-1]
            or_v = today["volume"].sum()
            rv = or_v / np.mean(past_or_vol) if np.mean(past_or_vol) > 0 else 0.0
            prev_close = daily["close"].iloc[-1]
            row.update({
                "or_open": round(or_o, 2), "or_high": round(or_h, 2), "or_low": round(or_l, 2),
                "or_close": round(or_c, 2), "or_volume": int(or_v), "rel_volume": round(rv, 2),
                "atr14": round(a, 2), "gap_pct": round((or_o / prev_close - 1) * 100, 2),
                "direction": "up" if or_c > or_o else ("down" if or_c < or_o else "flat"),
            })
            if or_c < p["min_price"]:
                row["reason"] = f"price below ${p['min_price']}"
            elif a < p["min_atr"]:
                row["reason"] = f"ATR ${a:.2f} below ${p['min_atr']}"
            elif rv < p["min_relative_volume"]:
                row["reason"] = f"relative volume {rv:.1f}x below {p['min_relative_volume']}x"
            elif row["direction"] == "flat":
                row["reason"] = "doji opening candle, no direction"
            elif row["direction"] == "down" and not ctx.limits.allow_short and p["bearish"] != "signal":
                row["reason"] = "bearish opening candle; shorting disabled"
            else:
                row["reason"] = "candidate"
            rows.append(row)

        scan = pd.DataFrame(rows)
        if "rel_volume" not in scan:
            scan["rel_volume"] = np.nan
        scan["rank"] = scan["rel_volume"].rank(ascending=False, method="first")
        cands = scan[scan["reason"] == "candidate"].sort_values("rel_volume", ascending=False)
        chosen = cands.head(int(p["top_n"]))
        scan.loc[cands.index.difference(chosen.index), "reason"] = f"ranked below top {p['top_n']} by relative volume"
        scan.loc[chosen.index, "selected"] = True
        scan.loc[chosen.index, "reason"] = "selected"

        passed = scan[~scan["selected"] & scan["reason"].ne("not enough data")]
        passed_txt = "; ".join(f"{r.symbol} ({r.reason})" for r in passed.head(6).itertuples()) or "none"

        tickets = []
        for r in chosen.itertuples():
            long = r.direction == "up"
            entry = round(r.or_high + 0.01, 2) if long else round(r.or_low - 0.01, 2)
            dist = p["stop_atr_fraction"] * r.atr14
            stop = round(entry - dist, 2) if long else round(entry + dist, 2)
            target = None
            if p["target_r"]:
                target = round(entry + p["target_r"] * dist * (1 if long else -1), 2)
            qty = size_position(entry, stop, ctx.state, ctx.limits)
            risks = ["day trade: flattened at the close whatever happens"]
            if abs(r.gap_pct) > 5:
                risks.append(f"large gap ({r.gap_pct:+.1f}%): gap-fill reversals are common")
            if r.rel_volume > 5:
                risks.append(f"extreme opening volume ({r.rel_volume:.1f}x): likely news; check for an offering or halt risk")
            if dist / entry < 0.004:
                risks.append("stop is very tight relative to price: normal noise can trigger it")
            d = DecisionRecord(
                setup=f"ORB-{n}m stocks-in-play",
                thesis=(
                    f"{r.symbol} printed a {'bullish' if long else 'bearish'} first {n}-minute candle "
                    f"(${r.or_open:.2f} to ${r.or_close:.2f}) on {r.rel_volume:.1f}x its usual opening volume, "
                    f"the #{int(r.rank)} most active open of {len(scan)} names scanned. Unusual opening "
                    f"activity usually means a catalyst; the rule bets the opening imbalance continues and "
                    f"{'buys a break above' if long else 'sells a break below'} the opening range at ${entry:.2f}."
                ),
                signals={
                    "rel_volume": r.rel_volume, "or_high": r.or_high, "or_low": r.or_low,
                    "or_range": round(r.or_high - r.or_low, 2), "atr14": r.atr14, "gap_pct": r.gap_pct,
                    "stop_distance": round(dist, 2),
                },
                invalidation=(
                    f"Stop ${stop:.2f} sits {p['stop_atr_fraction']:.0%} of the 14-day ATR (${r.atr14:.2f}) "
                    f"from entry. Trading back that far means the breakout failed."
                ),
                targets=(f"Take profit at {p['target_r']}R (${target:.2f}); otherwise exit at the close."
                         if target else "No target: hold to the close, as in the published rule."),
                alternatives=f"Passed on: {passed_txt}.",
                risks=risks,
            )
            tickets.append(OrderTicket(
                symbol=r.symbol, side="buy" if long else "sell_short", qty=qty, entry_type="stop",
                entry_price=entry, stop_price=stop, target_price=target, source=self.name, decision=d,
                mode=ctx.mode, created_at=pd.Timestamp(ctx.now).isoformat(timespec="seconds"),
                book="equities", exits={"flatten_at": "15:55", "expire_min": 120},
            ))
        return tickets, scan
