"""Crypto volatility breakout with a fee gate (long-only spot, 24/7).

Rule, on closed N-minute bars built from 1-minute data:
  - close breaks above the highest high of the previous `lookback` bars (Donchian breakout)
  - trend filter: close above its EMA(`ema_len`)
  - participation: bar volume >= `min_vol_ratio` x median volume of the lookback window
  - stop `stop_atr` x ATR below entry; target `target_atr` x ATR above (or none, trailing only)
  - trailing stop `trail_atr` x ATR once the trade is `trail_after_r` R in profit
  - time stop `max_hold_min`; cooldown `cooldown_min` after an exit
The fee gate: skip any signal whose target distance is less than `fee_multiple` x the venue's
round-trip cost. At retail fee tiers this is what separates "aggressive" from "donating fees":
published Bitcoin intraday-momentum edges are a few basis points per trade before costs.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..crypto import resample, round_trip_cost
from ..models import DecisionRecord, OrderTicket
from ..risk import DeskState, RiskLimits, size_position

DEFAULTS = {"bar_minutes": 60, "lookback": 24, "ema_len": 50, "atr_len": 14, "min_vol_ratio": 1.5,
            "stop_atr": 2.0, "target_atr": 6.0, "trail_atr": 3.0, "trail_after_r": 1.0,
            "max_hold_min": 2880, "cooldown_min": 120, "fee_multiple": 3.0, "slippage_bps": 5}


def _atr(b: pd.DataFrame, n: int) -> pd.Series:
    pc = b["close"].shift(1)
    tr = pd.concat([b["high"] - b["low"], (b["high"] - pc).abs(), (b["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


class CryptoBreakoutAgent:
    name = "crypto-breakout"

    def __init__(self, params: dict | None = None):
        self.p = {**DEFAULTS, **(params or {})}

    def evaluate(self, symbol: str, bars_1m: pd.DataFrame, venue: dict, state: DeskState,
                 limits: RiskLimits, mode: str = "paper", book: str = "crypto") -> tuple[OrderTicket | None, dict]:
        """Look at the latest closed bar. Returns (ticket or None, scan row explaining the decision)."""
        p = self.p
        b = resample(bars_1m, p["bar_minutes"])
        need = max(p["lookback"], p["ema_len"], p["atr_len"]) + 2
        row = {"symbol": symbol, "selected": False}
        if len(b) < need:
            row["reason"] = f"warming up ({len(b)}/{need} bars)"
            return None, row
        last = b.iloc[-1]
        prior_high = b["high"].iloc[-p["lookback"] - 1:-1].max()
        ema = b["close"].ewm(span=p["ema_len"], adjust=False).mean().iloc[-1]
        atr = _atr(b, p["atr_len"]).iloc[-1]
        vol_ratio = last["volume"] / max(b["volume"].iloc[-p["lookback"] - 1:-1].median(), 1e-12)
        entry = float(last["close"])
        rt = round_trip_cost(venue, "taker", "taker", p["slippage_bps"])
        target_pct = p["target_atr"] * atr / entry
        stop_dist = p["stop_atr"] * atr
        fee_r = rt * entry / stop_dist if stop_dist > 0 else np.inf
        bar_end = b.index[-1] + pd.Timedelta(minutes=p["bar_minutes"])
        row.update({"bar_end": bar_end, "close": round(entry, 4), "breakout_level": round(float(prior_high), 4),
                    "ema": round(float(ema), 4), "atr": round(float(atr), 4), "atr_pct": round(100 * atr / entry, 3),
                    "vol_ratio": round(float(vol_ratio), 2), "round_trip_cost_pct": round(100 * rt, 3),
                    "target_pct": round(100 * target_pct, 3), "fees_in_R": round(float(fee_r), 2)})
        if entry <= prior_high:
            row["reason"] = "no breakout"
        elif entry <= ema:
            row["reason"] = "breakout below trend EMA"
        elif vol_ratio < p["min_vol_ratio"]:
            row["reason"] = f"volume {vol_ratio:.1f}x median < {p['min_vol_ratio']}x"
        elif target_pct < p["fee_multiple"] * rt:
            row["reason"] = (f"fee gate: target {100 * target_pct:.2f}% < {p['fee_multiple']:g} x round-trip "
                             f"cost {100 * rt:.2f}%")
        else:
            row["reason"] = "selected"
        if row["reason"] != "selected":
            return None, row

        stop = entry - stop_dist
        target = entry + p["target_atr"] * atr if p["target_atr"] else None
        qty = size_position(entry, stop, state, limits, fractional=True)
        row["selected"] = True
        d = DecisionRecord(
            setup=f"crypto breakout {p['bar_minutes']}m",
            thesis=(f"{symbol} closed the {p['bar_minutes']}-minute bar ending {bar_end:%Y-%m-%d %H:%M} UTC at {entry:,.2f}, "
                    f"above the {p['lookback']}-bar high {prior_high:,.2f}, above its EMA{p['ema_len']} ({ema:,.2f}), on "
                    f"{vol_ratio:.1f}x median volume. Breakouts on expanding volume in an uptrend tend to extend; the "
                    f"target is {100 * target_pct:.2f}% away, {target_pct / rt:.1f}x the round-trip cost of {100 * rt:.2f}%."),
            signals={k: row[k] for k in ("breakout_level", "ema", "atr", "atr_pct", "vol_ratio",
                                         "round_trip_cost_pct", "target_pct", "fees_in_R")},
            invalidation=f"Stop {stop:,.2f} = entry - {p['stop_atr']} ATR: a close back inside the range that far means the breakout failed.",
            targets=(f"Target {target:,.2f} ({p['target_atr']} ATR); trailing stop {p['trail_atr']} ATR once {p['trail_after_r']}R in profit; "
                     f"time stop after {p['max_hold_min'] / 60:.0f} h."),
            risks=[f"fees and slippage cost about {fee_r:.2f}R per round trip at this venue",
                   "24/7 market: weekend and overnight liquidity is thinner; gaps through stops happen",
                   "spot long-only: no protection from a market-wide crypto selloff besides the stop"],
        )
        t = OrderTicket(symbol=symbol, side="buy", qty=qty, entry_type="market", entry_price=entry, stop_price=round(stop, 6),
                        target_price=round(target, 6) if target else None, source=self.name, decision=d, mode=mode,
                        created_at=bar_end.isoformat(timespec="seconds"), asset_type="crypto", book=book,
                        exits={"atr": float(atr), "trail_atr": p["trail_atr"], "trail_after_r": p["trail_after_r"],
                               "max_hold_min": p["max_hold_min"], "cooldown_min": p["cooldown_min"], "expire_min": 5})
        return t, row
