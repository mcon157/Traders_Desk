"""Realized volatility from bars, and a simple forecast to compare against implied volatility.

The options overlay asks one question: is the market charging less for movement (implied vol)
than this stock is actually delivering (realized vol)? Garman-Klass uses the full OHLC range of
each bar, so it needs fewer bars than close-to-close for the same precision.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EQUITY_BARS_PER_YEAR_1M = 252 * 390
CRYPTO_BARS_PER_YEAR_1M = 365 * 1440


def close_to_close(bars: pd.DataFrame, bars_per_year: float) -> float:
    r = np.log(bars["close"]).diff().dropna()
    return float(r.std(ddof=1) * np.sqrt(bars_per_year))


def garman_klass(bars: pd.DataFrame, bars_per_year: float) -> float:
    hl = np.log(bars["high"] / bars["low"])
    co = np.log(bars["close"] / bars["open"])
    var = 0.5 * hl**2 - (2 * np.log(2) - 1) * co**2
    return float(np.sqrt(max(var.mean(), 0.0) * bars_per_year))


def daily_vol(daily: pd.DataFrame, n: int = 20) -> float:
    """Annualized close-to-close vol of daily bars (captures overnight gaps intraday estimators miss)."""
    r = np.log(daily["close"]).diff().dropna().tail(n)
    return float(r.std(ddof=1) * np.sqrt(252))


def forecast_vol(intraday: pd.DataFrame, daily: pd.DataFrame | None = None, lookback_days: int = 10,
                 bars_per_year: float = EQUITY_BARS_PER_YEAR_1M, w_intraday: float = 0.5) -> dict:
    """Blend of recent intraday Garman-Klass vol and 20-day daily vol. Returns the parts so the
    decision record can show how the forecast was made."""
    days = sorted(set(intraday.index.date))[-lookback_days:]
    recent = intraday[np.isin(intraday.index.date, days)]
    gk = garman_klass(recent, bars_per_year)
    dv = daily_vol(daily) if daily is not None and len(daily) > 5 else np.nan
    if np.isnan(dv):
        f = gk
    else:
        f = w_intraday * gk + (1 - w_intraday) * dv
    return {"forecast": float(f), "gk_intraday": float(gk), "daily_cc": float(dv)}
