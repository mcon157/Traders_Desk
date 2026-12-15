import numpy as np
import pandas as pd
import pytest

from desk.pricing.american import (american_greeks, american_implied_vol, american_price, crr_american,
                                   exercise_boundary_now)
from desk.pricing.black_scholes import bs_greeks, bs_implied_vol, bs_price
from desk.pricing.vol import garman_klass


def test_american_call_no_dividend_equals_european():
    a = american_price(100, 100, 0.5, 0.05, 0.3, kind="call", steps=800)
    e = float(bs_price(100, 100, 0.5, 0.05, 0.3, kind="call"))
    assert a == pytest.approx(e, rel=2e-3)


def test_american_put_has_early_exercise_premium():
    a = american_price(100, 100, 0.5, 0.05, 0.3, kind="put", steps=800)
    e = float(bs_price(100, 100, 0.5, 0.05, 0.3, kind="put"))
    assert a > e


def test_deepxde_demo_reference_value():
    # the DeepXDE demo's reference setting: K=1, r=0.05, sigma=0.2, T=1, binomial N=2000, at S=K
    assert crr_american(1.0, 1.0, 1.0, 0.05, 0.2, steps=2000).price == pytest.approx(0.0609, abs=2e-4)


def test_put_worth_intrinsic_below_boundary():
    s_star = exercise_boundary_now(1.0, 1.0, 0.05, 0.2)
    assert 0.75 < s_star < 0.9
    s = s_star * 0.95
    assert american_price(s, 1.0, 1.0, 0.05, 0.2) == pytest.approx(1.0 - s, abs=1e-4)


def test_implied_vol_roundtrip():
    p = american_price(50, 52, 10 / 365, 0.045, 0.65, kind="put", steps=300)
    assert american_implied_vol(p, 50, 52, 10 / 365, 0.045, kind="put", steps=300) == pytest.approx(0.65, abs=2e-3)
    c = float(bs_price(50, 52, 0.25, 0.045, 0.4))
    assert bs_implied_vol(c, 50, 52, 0.25, 0.045) == pytest.approx(0.4, abs=1e-5)


def test_greeks_match_black_scholes_for_calls():
    g = american_greeks(100, 100, 0.25, 0.04, 0.35, kind="call", steps=400)
    b = bs_greeks(100, 100, 0.25, 0.04, 0.35, kind="call")
    assert g["delta"] == pytest.approx(float(b["delta"]), abs=0.01)
    assert g["gamma"] == pytest.approx(float(b["gamma"]), rel=0.05)


def test_garman_klass_recovers_vol():
    rng = np.random.default_rng(0)
    n, sub, sig = 5000, 50, 0.001                   # 50 sub-steps per bar give a real high/low
    path = 100 * np.exp(np.cumsum(rng.normal(0, sig / np.sqrt(sub), n * sub))).reshape(n, sub)
    o = np.concatenate([[100], path[:-1, -1]])
    bars = pd.DataFrame({"open": o, "high": np.maximum(path.max(1), o), "low": np.minimum(path.min(1), o),
                         "close": path[:, -1]})
    # discrete sampling of the high/low biases GK slightly low; it must still be close
    assert 0.85 * sig < garman_klass(bars, 1) < 1.05 * sig
