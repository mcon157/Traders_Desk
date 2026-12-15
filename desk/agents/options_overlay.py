"""Options overlay: express a stock signal through an American option when options are cheap.

The refinement the DeepXDE American-put demo points to: price the contract yourself as an
American option (early exercise included) and only buy it when the market's price looks low
next to the movement the stock is actually delivering.

For each stock ticket (from the ORB agent or from you):
  1. Direction picks the right: bullish -> call, bearish -> put. Puts are how the desk takes the
     short side, since Robinhood offers no stock short sales to agents.
  2. Liquidity filters: days to expiry, |delta| band, bid-ask spread, open interest, volume.
  3. Market implied vol (IV) from the quote mid, priced as American on a binomial tree.
  4. Forecast realized vol (sigma_f) from recent bars (desk.pricing.vol).
  5. Vol edge: model value at sigma_f vs. the ask. Positive edge = the option is priced for
     less movement than the stock has been making.
  6. Scenario repricing at the stock's own stop and target (sticky IV, after the expected hold),
     net of the exit half-spread. That turns the stock plan into an option stop, target and
     payoff ratio.
  7. For puts, the early-exercise boundary S*: below it a put has no time value left and
     behaves like a short stock position with worse fills; the overlay avoids those strikes.
  8. Size by premium at risk (option risk caps in the risk profile). If one contract is already
     too much risk for the book, the trade is skipped and the report says so.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from ..models import DecisionRecord, OrderTicket
from ..pricing.american import american_greeks, american_implied_vol, american_price, exercise_boundary_now
from ..risk import DeskState, RiskLimits, size_position

DEFAULTS = {
    "min_dte": 1, "max_dte": 10, "min_abs_delta": 0.35, "max_abs_delta": 0.65,
    "max_spread_pct": 0.10, "min_open_interest": 100, "min_volume": 10,
    "min_vol_edge": 0.0,          # require model value at forecast vol >= ask * (1 + this)
    "min_payoff_ratio": 1.5,      # option gain at the stock target / option loss at the stock stop
    "hold_hours": 2.0,            # expected time to reach the target (theta cost in the scenario)
    "risk_free": 0.045, "steps": 200,
}


def _years_to_expiry(expiry, now) -> float:
    exp = pd.Timestamp(expiry) + pd.Timedelta(hours=16)
    return max((exp - pd.Timestamp(now)).total_seconds() / (365 * 24 * 3600), 1e-6)


def contract_label(symbol, expiry, kind, strike) -> str:
    return f"{symbol} {pd.Timestamp(expiry).date()} {'C' if kind == 'call' else 'P'} {strike:g}"


class OptionsOverlay:
    name = "options-overlay"

    def __init__(self, params: dict | None = None):
        self.p = {**DEFAULTS, **(params or {})}

    def convert(self, stock: OrderTicket, chain: pd.DataFrame, spot: float, vol: dict, now: datetime,
                state: DeskState, limits: RiskLimits) -> tuple[OrderTicket | None, pd.DataFrame]:
        """stock: a stock ticket ('buy' = bullish, 'sell_short' = bearish) with entry/stop and
        optionally a target. chain columns: expiry, strike, kind, bid, ask, volume, open_interest."""
        p = self.p
        kind = "call" if stock.is_long else "put"
        r, steps = p["risk_free"], p["steps"]
        s_stop = stock.stop_price
        dist = abs(stock.entry_price - stock.stop_price)
        s_tgt = stock.target_price or (stock.entry_price + (3 if stock.is_long else -3) * dist)
        sig_f = vol["forecast"]
        hold = p["hold_hours"] / (365 * 24)

        rows = []
        for c in chain[chain["kind"] == kind].itertuples():
            row = {"contract": contract_label(stock.symbol, c.expiry, kind, c.strike), "strike": c.strike,
                   "expiry": pd.Timestamp(c.expiry).date(), "bid": c.bid, "ask": c.ask, "ok": False}
            T = _years_to_expiry(c.expiry, now)
            dte = T * 365
            mid = 0.5 * (c.bid + c.ask)
            spread = (c.ask - c.bid) / mid if mid > 0 else np.inf
            row.update({"dte": round(dte, 2), "spread_pct": round(100 * spread, 1),
                        "oi": int(c.open_interest), "volume": int(c.volume)})
            if not p["min_dte"] <= dte <= p["max_dte"]:
                row["reason"] = f"{dte:.1f} days to expiry outside {p['min_dte']}-{p['max_dte']}"
            elif c.bid <= 0 or spread > p["max_spread_pct"]:
                row["reason"] = f"spread {100 * spread:.0f}% of mid > {100 * p['max_spread_pct']:.0f}%"
            elif c.open_interest < p["min_open_interest"] or c.volume < p["min_volume"]:
                row["reason"] = "thin: open interest or volume below minimum"
            else:
                iv = american_implied_vol(mid, spot, c.strike, T, r, kind=kind, steps=steps)
                if np.isnan(iv):
                    row["reason"] = "no time value (implied vol undefined)"
                    rows.append(row)
                    continue
                g = american_greeks(spot, c.strike, T, r, iv, kind=kind, steps=steps)
                fair = american_price(spot, c.strike, T, r, sig_f, kind=kind, steps=steps)
                edge = fair / c.ask - 1
                half = spread / 2
                v_stop = american_price(s_stop, c.strike, max(T - hold / 4, 1e-6), r, iv, kind=kind, steps=steps) * (1 - half)
                v_tgt = american_price(s_tgt, c.strike, max(T - hold, 1e-6), r, iv, kind=kind, steps=steps) * (1 - half)
                loss, gain = c.ask - v_stop, v_tgt - c.ask
                payoff = gain / loss if loss > 0 else np.inf
                row.update({"iv": round(iv, 4), "fair_at_forecast": round(fair, 3), "vol_edge_pct": round(100 * edge, 1),
                            "delta": round(g["delta"], 3), "gamma": round(g["gamma"], 4), "theta_day": round(g["theta"], 3),
                            "opt_stop": round(v_stop, 2), "opt_target": round(v_tgt, 2), "payoff_ratio": round(payoff, 2)})
                if not p["min_abs_delta"] <= abs(g["delta"]) <= p["max_abs_delta"]:
                    row["reason"] = f"delta {g['delta']:+.2f} outside {p['min_abs_delta']}-{p['max_abs_delta']} in size"
                elif edge < p["min_vol_edge"]:
                    row["reason"] = f"no vol edge: ask ${c.ask:.2f} vs ${fair:.2f} at forecast vol"
                elif payoff < p["min_payoff_ratio"]:
                    row["reason"] = f"payoff ratio {payoff:.2f} < {p['min_payoff_ratio']}"
                else:
                    row["reason"] = "candidate"
                    row["ok"] = True
            rows.append(row)

        table = pd.DataFrame(rows)
        if table.empty or not table["ok"].any():
            return None, table
        cands = table[table["ok"]].copy()
        cands["score"] = cands["payoff_ratio"] * (1 + cands["vol_edge_pct"] / 100)
        cands = cands.sort_values("score", ascending=False)

        best = None
        for i, b in cands.iterrows():
            T = _years_to_expiry(b.expiry, now)
            s_star = exercise_boundary_now(b.strike, T, r, b.iv, steps=steps) if kind == "put" else np.nan
            if kind == "put" and not np.isnan(s_star) and spot <= s_star * 1.02:
                table.loc[i, "reason"] = f"at/inside early-exercise region (S* = ${s_star:.2f}): no time value"
                continue
            best, best_i, best_sstar = b, i, s_star
            break
        if best is None:
            return None, table

        qty = size_position(best.ask, best.opt_stop, state, limits, multiplier=100, asset_type="option")
        if qty < 1:
            risk1 = (best.ask - best.opt_stop) * 100
            table.loc[best_i, "reason"] = (f"one contract risks ${risk1:,.0f} "
                                           f"({100 * risk1 / state.equity:.0f}% of book), above the {limits.max_option_risk_pct}% option cap")
            return None, table
        table.loc[best_i, "reason"] = "selected"
        table.loc[cands.index.difference([best_i]), "reason"] = table.loc[cands.index.difference([best_i]), "reason"].replace("candidate", "lower score")

        others = table[table["reason"] != "selected"].head(5)
        alt = "; ".join(f"{o.contract} ({o.reason})" for o in others.itertuples()) or "none"
        d = DecisionRecord(
            setup=f"{stock.decision.setup} + options overlay",
            thesis=(f"{stock.decision.thesis} Expressed as a {kind}: the {best.contract} is priced at "
                    f"{100 * best.iv:.0f}% implied vol while the stock's forecast realized vol is {100 * sig_f:.0f}%, "
                    f"so the American model values it at ${best.fair_at_forecast:.2f} against a ${best.ask:.2f} ask "
                    f"({best.vol_edge_pct:+.0f}% edge)."),
            signals={**{k: v for k, v in stock.decision.signals.items()},
                     "spot": round(spot, 2), "iv": best.iv, "forecast_vol": round(sig_f, 4),
                     "gk_intraday_vol": round(vol.get("gk_intraday", np.nan), 4), "daily_vol": round(vol.get("daily_cc", np.nan), 4),
                     "vol_edge_pct": best.vol_edge_pct, "delta": best.delta, "gamma": best.gamma, "theta_day": best.theta_day,
                     "dte": best.dte, "spread_pct": best.spread_pct, "payoff_ratio": best.payoff_ratio},
            invalidation=(f"Exit when the stock trades through its own stop ${s_stop:.2f}; the model puts the option "
                          f"near ${best.opt_stop:.2f} there after the exit half-spread."),
            targets=f"Stock target ${s_tgt:.2f} maps to about ${best.opt_target:.2f} for the option; otherwise exit before the close.",
            alternatives=f"Other contracts: {alt}.",
            risks=[f"theta: about ${-best.theta_day * 100:.2f} per contract per day",
                   f"bid-ask spread {best.spread_pct:.1f}% of mid is paid on the way in and out",
                   "the model assumes implied vol stays put; an IV drop after a news spike hurts even if the stock moves right"]
                  + ([f"early-exercise boundary S* = ${best_sstar:.2f}"] if kind == "put" and not np.isnan(best_sstar) else [])
                  + stock.decision.risks,
        )
        t = OrderTicket(
            symbol=stock.symbol, side="buy", qty=qty, entry_type="limit", entry_price=float(best.ask),
            stop_price=float(best.opt_stop), target_price=float(best.opt_target), source=f"{stock.source}+options",
            decision=d, mode=stock.mode, created_at=stock.created_at, asset_type="option",
            contract=best.contract, multiplier=100, book=stock.book,
            exits={"underlying_stop": s_stop, "underlying_target": s_tgt, "iv_entry": float(best.iv), "kind": kind,
                   "strike": float(best.strike), "expiry": str(best.expiry), "spread_pct": float(best.spread_pct) / 100,
                   "risk_free": r, "flatten_at": "15:55"},
        )
        return t, table
