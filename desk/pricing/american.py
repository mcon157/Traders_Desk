"""American options on a Cox-Ross-Rubinstein binomial tree.

This is the same reference model the DeepXDE American-put demo validates its PINN against
(CRR with u = exp(sigma*sqrt(dt)), d = 1/u). It is fast enough to reprice every bar of a session.

The early-exercise boundary S*(t) is read off the tree: for a put, the highest node price at
each time step where exercising beats holding. Below S*(t) the put is worth exactly K - S and
has no time value left.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq


@dataclass
class AmericanResult:
    price: float
    boundary_t: np.ndarray | None = None   # calendar time from now (years) of each step
    boundary_s: np.ndarray | None = None   # exercise boundary S*(t); NaN where no exercise region
    delta: float = float("nan")            # from the tree's own nodes at steps 1 and 2
    gamma: float = float("nan")
    theta: float = float("nan")            # per year


def crr_american(S: float, K: float, T: float, r: float, sigma: float, q: float = 0.0,
                 kind: str = "put", steps: int = 400, boundary: bool = False) -> AmericanResult:
    if T <= 0:
        payoff = max(K - S, 0.0) if kind == "put" else max(S - K, 0.0)
        return AmericanResult(payoff)
    dt = T / steps
    u = np.exp(sigma * np.sqrt(dt))
    d = 1.0 / u
    disc = np.exp(-r * dt)
    p = (np.exp((r - q) * dt) - d) / (u - d)
    if not 0.0 < p < 1.0:
        raise ValueError("risk-neutral probability outside (0,1): steps too few for these inputs")
    j = np.arange(steps + 1)
    prices = S * u ** (steps - 2 * j)                 # node prices at maturity, high to low
    sign = -1.0 if kind == "put" else 1.0
    values = np.maximum(sign * (prices - K), 0.0)
    bnd = np.full(steps, np.nan) if boundary else None
    snap = {}
    for i in range(steps - 1, -1, -1):
        prices = prices[:-1] * d                       # node prices at step i
        cont = disc * (p * values[:-1] + (1 - p) * values[1:])
        exer = np.maximum(sign * (prices - K), 0.0)
        ex_mask = (exer > cont + 1e-12) & (exer > 0)
        values = np.where(ex_mask, exer, cont)
        if boundary and ex_mask.any():
            bnd[i] = prices[ex_mask].max() if kind == "put" else prices[ex_mask].min()
        if i in (1, 2):
            snap[i] = (prices.copy(), values.copy())
    res = AmericanResult(float(values[0]))
    if 1 in snap and 2 in snap:
        (s1, v1), (s2, v2) = snap[1], snap[2]
        res.delta = float((v1[0] - v1[1]) / (s1[0] - s1[1]))
        d_up = (v2[0] - v2[1]) / (s2[0] - s2[1])
        d_dn = (v2[1] - v2[2]) / (s2[1] - s2[2])
        res.gamma = float((d_up - d_dn) / (0.5 * (s2[0] - s2[2])))
        res.theta = float((v2[1] - res.price) / (2 * dt))
    if boundary:
        res.boundary_t = np.arange(steps) * dt
        res.boundary_s = bnd
    return res


def american_price(S, K, T, r, sigma, q=0.0, kind="put", steps=400, smooth=True) -> float:
    """CRR price. smooth=True averages N and N+1 steps, which cancels most of the tree's
    odd/even oscillation (matters for bump-and-reprice Greeks)."""
    p = crr_american(S, K, T, r, sigma, q, kind, steps).price
    if smooth:
        p = 0.5 * (p + crr_american(S, K, T, r, sigma, q, kind, steps + 1).price)
    return p


def american_greeks(S, K, T, r, sigma, q=0.0, kind="put", steps=400) -> dict:
    """Delta and gamma from the tree's nodes (averaged over N and N+1 steps), theta per calendar
    day, vega per vol point (bump and reprice)."""
    a = crr_american(S, K, T, r, sigma, q, kind, steps)
    b = crr_american(S, K, T, r, sigma, q, kind, steps + 1)
    p0 = 0.5 * (a.price + b.price)
    if not np.isfinite(a.gamma):        # T too small for a tree snapshot: fall back to bumps
        h = max(S * 0.01, 1e-4)
        pu = american_price(S + h, K, T, r, sigma, q, kind, steps)
        pd_ = american_price(S - h, K, T, r, sigma, q, kind, steps)
        delta, gamma = (pu - pd_) / (2 * h), (pu - 2 * p0 + pd_) / h**2
    else:
        delta, gamma = 0.5 * (a.delta + b.delta), 0.5 * (a.gamma + b.gamma)
    pt = american_price(S, K, max(T - 1 / 365, 1e-6), r, sigma, q, kind, steps)
    pv = american_price(S, K, T, r, sigma + 0.01, q, kind, steps)
    return {"price": p0, "delta": delta, "gamma": gamma, "theta": pt - p0, "vega": pv - p0}


def american_implied_vol(price, S, K, T, r, q=0.0, kind="put", steps=300, lo=0.01, hi=4.0) -> float:
    intrinsic = max(K - S, 0.0) if kind == "put" else max(S - K, 0.0)
    if price <= intrinsic + 1e-6:
        return float("nan")      # no time value: implied vol undefined
    f = lambda s: american_price(S, K, T, r, s, q, kind, steps) - price
    try:
        return brentq(f, lo, hi, xtol=1e-5)
    except ValueError:
        return float("nan")


def exercise_boundary_now(K, T, r, sigma, q=0.0, kind="put", steps=400, tol=1e-4) -> float:
    """S*(today) for a put: the highest spot price at which the option is worth only its intrinsic
    value (exercise optimal). Found by bisection on the time value. NaN if there is none."""
    if kind != "put":
        raise NotImplementedError("boundary search implemented for puts")
    gap = lambda s: american_price(s, K, T, r, sigma, q, kind, steps) - (K - s)
    lo, hi = 1e-6 * K, K
    if gap(lo) > tol * K:
        return float("nan")
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if gap(mid) > tol * K:
            hi = mid
        else:
            lo = mid
    return float(lo)
