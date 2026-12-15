"""Black-Scholes(-Merton) European options: price, Greeks, implied volatility.

Units: T in years, r and q continuously compounded, sigma annualized.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import brentq
from scipy.special import ndtr


def _d1d2(S, K, T, r, sigma, q):
    S, K, T, sigma = map(np.asarray, (S, K, T, sigma))
    vt = sigma * np.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma**2) * T) / vt
    return d1, d1 - vt


def bs_price(S, K, T, r, sigma, q=0.0, kind="call"):
    d1, d2 = _d1d2(S, K, T, r, sigma, q)
    if kind == "call":
        return S * np.exp(-q * T) * ndtr(d1) - K * np.exp(-r * T) * ndtr(d2)
    return K * np.exp(-r * T) * ndtr(-d2) - S * np.exp(-q * T) * ndtr(-d1)


def bs_greeks(S, K, T, r, sigma, q=0.0, kind="call") -> dict:
    d1, d2 = _d1d2(S, K, T, r, sigma, q)
    pdf = np.exp(-0.5 * d1**2) / np.sqrt(2 * np.pi)
    gamma = np.exp(-q * T) * pdf / (S * sigma * np.sqrt(T))
    vega = S * np.exp(-q * T) * pdf * np.sqrt(T) / 100           # per 1 vol point
    if kind == "call":
        delta = np.exp(-q * T) * ndtr(d1)
        theta = (-S * np.exp(-q * T) * pdf * sigma / (2 * np.sqrt(T))
                 - r * K * np.exp(-r * T) * ndtr(d2) + q * S * np.exp(-q * T) * ndtr(d1)) / 365
    else:
        delta = -np.exp(-q * T) * ndtr(-d1)
        theta = (-S * np.exp(-q * T) * pdf * sigma / (2 * np.sqrt(T))
                 + r * K * np.exp(-r * T) * ndtr(-d2) - q * S * np.exp(-q * T) * ndtr(-d1)) / 365
    return {"delta": delta, "gamma": gamma, "vega": vega, "theta": theta}   # theta per calendar day


def bs_implied_vol(price, S, K, T, r, q=0.0, kind="call", lo=1e-4, hi=5.0) -> float:
    intrinsic = max(S - K, 0.0) if kind == "call" else max(K - S, 0.0)
    if price <= intrinsic * np.exp(-r * T) + 1e-10:
        return float("nan")
    f = lambda s: float(bs_price(S, K, T, r, s, q, kind)) - price
    try:
        return brentq(f, lo, hi, xtol=1e-7)
    except ValueError:
        return float("nan")
