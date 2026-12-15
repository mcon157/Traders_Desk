"""SYNTHETIC market generator for demos and tests. Not real prices.

Symbols are named DEMO-* on purpose so a synthetic report can never be mistaken for a real one.
Some days a symbol is "in play": heavier opening volume, a gap, and a trend for the session,
which is the situation the ORB agent looks for.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MINUTES = 390  # 09:30-15:59


def synthetic_market(n_symbols: int = 10, days: int = 20, start: str = "2026-11-02",
                     seed: int = 7) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start, periods=days)
    minute = np.arange(MINUTES)
    u_shape = 1.0 + 2.5 * np.exp(-minute / 25) + 1.2 * np.exp(-(MINUTES - 1 - minute) / 30)
    out = {}
    for i in range(n_symbols):
        sym = f"DEMO-{chr(ord('A') + i)}"
        price = float(rng.uniform(6, 90))
        daily_sigma = float(rng.uniform(0.03, 0.07))      # high-beta names
        base_vol = float(rng.uniform(2e3, 3e4))
        frames = []
        for d in dates:
            in_play = rng.random() < 0.18
            gap = rng.normal(0, 0.01) + (rng.normal(0, 0.05) if in_play else 0.0)
            trend = (rng.choice([-1, 1]) * rng.uniform(0.02, 0.08)) if in_play else 0.0
            sig = daily_sigma / np.sqrt(MINUTES) * np.sqrt(u_shape / u_shape.mean())
            rets = rng.normal(trend / MINUTES, sig)
            if in_play:  # make the opening candle agree with the day's direction more often than not
                rets[:5] += np.sign(trend) * abs(rng.normal(0.002, 0.002))
            open0 = price * np.exp(gap)
            closes = open0 * np.exp(np.cumsum(rets))
            opens = np.concatenate([[open0], closes[:-1]])
            wiggle = np.abs(rng.normal(0, sig * 0.4))
            highs = np.maximum(opens, closes) * (1 + wiggle)
            lows = np.minimum(opens, closes) * (1 - wiggle)
            mult = rng.uniform(3, 7) if in_play else rng.uniform(0.7, 1.3)
            vol = base_vol * u_shape * mult * rng.lognormal(0, 0.35, MINUTES)
            idx = pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=MINUTES, freq="min")
            frames.append(pd.DataFrame({
                "open": opens.round(2), "high": highs.round(2), "low": lows.round(2),
                "close": closes.round(2), "volume": vol.round(0).astype(int),
            }, index=idx))
            price = float(closes[-1])
        out[sym] = pd.concat(frames)
    return out


def synthetic_crypto(symbols=("DEMO-BTC", "DEMO-ETH", "DEMO-SOL"), days: int = 30, start: str = "2026-11-01",
                     seed: int = 21) -> dict[str, pd.DataFrame]:
    """SYNTHETIC 24/7 1-minute crypto bars. Not real prices.

    Volatility clusters in regimes (and volume rises with volatility) but returns have NO drift and
    no momentum: there is deliberately no edge to find. A strategy run on this data should lose
    about what it pays in fees and slippage, which makes it a clean test of cost drag."""
    rng = np.random.default_rng(seed)
    n = days * 1440
    idx = pd.date_range(start, periods=n, freq="min")
    out = {}
    for i, sym in enumerate(symbols):
        price = [60000.0, 3000.0, 150.0][i % 3] * rng.uniform(0.9, 1.1)
        base = rng.uniform(0.0006, 0.0012)               # per-minute vol (~2.3-4.5% daily)
        mult = np.ones(n)
        k = 0
        while k < n:                                     # volatility regimes of 2-12 hours
            L = int(rng.integers(120, 720))
            mult[k:k + L] = rng.choice([0.6, 1.0, 1.0, 1.8])
            k += L
        sig = base * mult
        rets = rng.normal(-0.5 * sig**2, sig)            # martingale prices
        closes = price * np.exp(np.cumsum(rets))
        opens = np.concatenate([[price], closes[:-1]])
        wig = np.abs(rng.normal(0, sig * 0.5))
        vol = rng.lognormal(0, 0.5, n) * mult**1.5
        out[sym] = pd.DataFrame({"open": opens, "high": np.maximum(opens, closes) * (1 + wig),
                                 "low": np.minimum(opens, closes) * (1 - wig), "close": closes,
                                 "volume": vol}, index=idx)
    return out


def synthetic_chain(symbol: str, spot: float, now, iv: float, spread_pct: float = 0.06, seed: int = 0,
                    expiries_days=(3, 10), n_strikes: int = 9) -> pd.DataFrame:
    """SYNTHETIC option chain priced with the American model at a chosen IV, with a bid-ask spread."""
    from .pricing.american import american_price

    rng = np.random.default_rng(seed)
    now = pd.Timestamp(now)
    step = max(round(spot * 0.025, 1), 0.5)
    base = round(spot / step) * step
    rows = []
    for dd in expiries_days:
        exp = (now + pd.Timedelta(days=dd)).normalize()
        T = max((exp + pd.Timedelta(hours=16) - now).total_seconds() / (365 * 86400), 1e-6)
        for j in range(-(n_strikes // 2), n_strikes // 2 + 1):
            K = round(base + j * step, 2)
            for kind in ("call", "put"):
                mid = american_price(spot, K, T, 0.045, iv, kind=kind, steps=120)
                if mid < 0.05:
                    continue
                half = mid * spread_pct / 2
                rows.append({"expiry": exp.date(), "strike": K, "kind": kind, "bid": round(mid - half, 2),
                             "ask": round(mid + half, 2), "volume": int(rng.integers(20, 3000)),
                             "open_interest": int(rng.integers(150, 20000))})
    return pd.DataFrame(rows)
