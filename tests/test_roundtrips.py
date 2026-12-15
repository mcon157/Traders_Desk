import pandas as pd
import pytest

from desk.analysis.metrics import max_drawdown, summarize
from desk.analysis.roundtrips import build_roundtrips
from desk.models import DecisionRecord, OrderTicket


def fills(rows):
    cols = ["time", "symbol", "side", "qty", "price", "source", "ticket_id"]
    df = pd.DataFrame(rows, columns=cols)
    df["asset_type"], df["contract"], df["fees"], df["note"], df["broker"] = "equity", "", 0.0, "", "paper"
    df["fill_id"] = [f"f{i}" for i in range(len(df))]
    return df


def test_scale_in_out_is_one_trade():
    df = fills([
        ("2026-12-01 09:40", "MP", "buy", 100, 10.0, "human", "tk1"),
        ("2026-12-01 09:50", "MP", "buy", 100, 11.0, "human", ""),
        ("2026-12-01 10:30", "MP", "sell", 150, 12.0, "human", ""),
        ("2026-12-01 11:00", "MP", "sell", 50, 9.0, "human", ""),
    ])
    t = build_roundtrips(df)
    assert len(t) == 1
    assert t.loc[0, "pnl"] == pytest.approx(-(1000 + 1100) + 1800 + 450)
    assert t.loc[0, "entry_price"] == pytest.approx(10.5)
    assert t.loc[0, "ticket_id"] == "tk1"


def test_sources_are_separate_and_r_multiple():
    tk = OrderTicket(symbol="MP", side="buy", qty=100, entry_type="stop", entry_price=10, stop_price=9.5,
                     target_price=None, source="orb-5m", decision=DecisionRecord(setup="ORB", thesis=""), id="tk2")
    df = fills([
        ("2026-12-01 09:36", "MP", "buy", 100, 10.0, "orb-5m", "tk2"),
        ("2026-12-01 09:40", "MP", "buy", 10, 10.2, "human", ""),
        ("2026-12-01 15:59", "MP", "sell", 100, 11.0, "orb-5m", "tk2"),
        ("2026-12-01 10:00", "MP", "sell", 10, 10.0, "human", ""),
    ])
    t = build_roundtrips(df, {"tk2": tk}).set_index("source")
    assert t.loc["orb-5m", "pnl"] == pytest.approx(100.0)
    assert t.loc["orb-5m", "r_multiple"] == pytest.approx(2.0)   # $100 / ($0.50 * 100)
    assert t.loc["human", "pnl"] == pytest.approx(-2.0)


def test_short_trade():
    df = fills([
        ("2026-12-01 09:36", "X", "sell_short", 10, 20.0, "a", ""),
        ("2026-12-01 10:00", "X", "buy_to_cover", 10, 19.0, "a", ""),
    ])
    t = build_roundtrips(df)
    assert t.loc[0, "direction"] == "short" and t.loc[0, "pnl"] == pytest.approx(10.0)


def test_open_position_not_counted():
    df = fills([("2026-12-01 09:36", "X", "buy", 10, 20.0, "a", "")])
    assert build_roundtrips(df).empty


def test_metrics():
    assert max_drawdown(pd.Series([100, 50, 120, 20])) == -100
    tr = pd.DataFrame({"pnl": [300.0, -100.0, -100.0], "r_multiple": [3, -1, -1], "hold_minutes": [1, 1, 1]})
    s = summarize(tr)
    assert s["win_rate_pct"] == pytest.approx(33.3)
    assert s["profit_factor"] == 1.5
    assert s["expectancy_R"] == pytest.approx(0.33)
