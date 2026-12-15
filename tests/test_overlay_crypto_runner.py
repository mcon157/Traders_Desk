import json

import numpy as np
import pandas as pd
import pytest

from desk.agents.crypto_breakout import CryptoBreakoutAgent
from desk.agents.options_overlay import OptionsOverlay
from desk.broker.paper_book import PaperBook
from desk.crypto import parse_coinbase_candles, parse_kraken_ohlc, resample, round_trip_cost
from desk.journal import Journal
from desk.models import DecisionRecord, OrderTicket
from desk.risk import DeskState, RiskLimits
from desk.sim import synthetic_chain, synthetic_crypto

LIM = RiskLimits(name="t", max_risk_per_trade_pct=2.0, max_daily_loss_pct=6.0, max_open_positions=3,
                 max_position_pct=100.0, min_price=0.0, min_reward_risk=1.5, no_new_entries_after="23:59",
                 max_option_risk_pct=20.0, max_option_premium_pct=40.0)


def stock_ticket(side="sell_short", entry=40.0, stop=40.6):
    return OrderTicket(symbol="DEMO-X", side=side, qty=10, entry_type="stop", entry_price=entry, stop_price=stop,
                       target_price=None, source="orb-5m", created_at="2026-12-07T09:35:00",
                       decision=DecisionRecord(setup="ORB-5m", thesis="test", signals={"rel_volume": 3.0}))


def test_overlay_turns_bearish_signal_into_put_when_options_are_cheap():
    chain = synthetic_chain("DEMO-X", 40.0, "2026-12-07 09:35", iv=0.45, seed=1)
    st = DeskState(equity=1000, buying_power=1000)
    t, table = OptionsOverlay().convert(stock_ticket(), chain, 40.0, {"forecast": 0.70}, pd.Timestamp("2026-12-07 09:35"), st, LIM)
    assert t is not None and t.asset_type == "option" and " P " in t.contract
    assert t.multiplier == 100 and t.qty >= 1 and t.stop_price < t.entry_price < t.target_price
    assert t.exits["underlying_stop"] == pytest.approx(40.6)
    assert (table["reason"] == "selected").sum() == 1
    assert t.risk_dollars <= 1000 * LIM.max_option_risk_pct / 100 + 1e-6


def test_overlay_declines_when_options_are_rich():
    chain = synthetic_chain("DEMO-X", 40.0, "2026-12-07 09:35", iv=1.20, seed=1)
    st = DeskState(equity=1000, buying_power=1000)
    t, table = OptionsOverlay().convert(stock_ticket(), chain, 40.0, {"forecast": 0.50}, pd.Timestamp("2026-12-07 09:35"), st, LIM)
    assert t is None and table["reason"].str.contains("no vol edge").any()


def test_overlay_skips_when_one_contract_is_too_big_for_the_book():
    chain = synthetic_chain("DEMO-X", 40.0, "2026-12-07 09:35", iv=0.45, seed=1)
    tiny = DeskState(equity=50, buying_power=50)
    t, table = OptionsOverlay().convert(stock_ticket(), chain, 40.0, {"forecast": 0.70}, pd.Timestamp("2026-12-07 09:35"), tiny, LIM)
    assert t is None and table["reason"].str.contains("one contract risks").any()


def test_feed_parsers():
    cb = parse_coinbase_candles([[1764979260, 99, 101, 100, 100.5, 2.0], [1764979200, 98, 100, 99, 100, 1.0]])
    assert list(cb.columns) == ["open", "high", "low", "close", "volume"] and cb.index.is_monotonic_increasing
    kr = parse_kraken_ohlc({"error": [], "result": {"XXBTZUSD": [[1764979200, "99", "100", "98", "100", "99.5", "1.0", 5]], "last": 1}})
    assert kr["close"].iloc[0] == 100.0


def test_resample_drops_incomplete_bucket():
    idx = pd.date_range("2026-12-07 00:00", periods=130, freq="min")
    b = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0}, index=idx)
    r = resample(b, 60)
    assert len(r) == 2  # 00:00 and 01:00 complete; 02:00-02:09 still forming


def test_fee_gate_blocks_small_targets():
    data = synthetic_crypto(days=12, seed=3)
    agent = CryptoBreakoutAgent({"bar_minutes": 15, "lookback": 20, "fee_multiple": 50})  # impossible hurdle
    st = DeskState(equity=250, buying_power=250)
    rows = []
    for end in range(3000, len(data["DEMO-BTC"]), 15):
        t, row = agent.evaluate("DEMO-BTC", data["DEMO-BTC"].iloc[:end], {"maker_bps": 40, "taker_bps": 80}, st, LIM)
        assert t is None
        rows.append(row["reason"])
    assert any(r.startswith("fee gate") for r in rows)
    assert round_trip_cost({"maker_bps": 40, "taker_bps": 80}, slippage_bps=5) == pytest.approx(0.017)


def test_paper_book_trailing_stop_fees_and_restart(tmp_path):
    j = Journal(tmp_path / "j")
    book = PaperBook("crypto", j, maker_bps=40, taker_bps=80, slippage_bps=0)
    t = OrderTicket(symbol="BTC-USD", side="buy", qty=0.01, entry_type="market", entry_price=100.0, stop_price=98.0,
                    target_price=None, source="crypto-breakout", created_at="2026-12-07T00:00:00", asset_type="crypto",
                    book="crypto", decision=DecisionRecord(setup="s", thesis=""),
                    exits={"atr": 1.0, "trail_atr": 1.5, "trail_after_r": 1.0, "max_hold_min": 600})
    book.submit(t)
    bar = lambda o, h, l, c: {"open": o, "high": h, "low": l, "close": c}
    book.on_bar("BTC-USD", "2026-12-07 00:00", bar(100, 100.5, 99.5, 100.2))     # entry at 100 (taker fee)
    book.on_bar("BTC-USD", "2026-12-07 00:01", bar(100.2, 104, 100.1, 103.8))   # +4: trail arms at 104-1.5
    book2 = PaperBook("crypto", j, maker_bps=40, taker_bps=80, slippage_bps=0)  # simulate a restart
    assert book2.pos[t.id]["stop"] == pytest.approx(102.5)
    fills = book2.on_bar("BTC-USD", "2026-12-07 00:02", bar(103.5, 103.6, 102.0, 102.2))
    assert fills and fills[0].note == "trail" and fills[0].price == pytest.approx(102.5)
    f = j.fills()
    assert f["fees"].sum() == pytest.approx(0.01 * 100 * 0.008 + 0.01 * 102.5 * 0.008)
    assert set(f["book"]) == {"crypto"}


def test_runner_crypto_tick_offline(tmp_path, monkeypatch):
    import desk.runner as runner_mod
    from desk.config import load_config

    cfg = load_config()
    cfg["journal_dir"] = str(tmp_path / "journal")
    cfg["runner"]["crypto_store"] = str(tmp_path / "store")
    cfg["books"]["crypto"]["symbols"] = ["DEMO-BTC"]
    data = synthetic_crypto(symbols=("DEMO-BTC",), days=6, seed=5)["DEMO-BTC"]
    calls = {"n": 0}

    def fake_update(symbol, store_dir, lookback_minutes=600):
        calls["n"] += 1
        return data.iloc[: 8000 + 60 * calls["n"]]

    monkeypatch.setattr(runner_mod, "update_store", fake_update)
    r = runner_mod.Runner(cfg, ["crypto"])
    for _ in range(3):
        r.crypto_tick(pd.Timestamp("2026-12-07"))
    r.heartbeat(pd.Timestamp("2026-12-07"))
    hb = json.loads((tmp_path / "journal" / "heartbeat.json").read_text())
    assert hb["mode"] == "paper" and "crypto" in hb["books"]
    assert (tmp_path / "journal" / "runner_state.json").exists()
