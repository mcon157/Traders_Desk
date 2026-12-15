from datetime import datetime

from desk.approval import confirmation_phrase, phrase_matches
from desk.models import DecisionRecord, OrderTicket
from desk.risk import DeskState, RiskLimits, check_ticket, size_position

LIM = RiskLimits(name="t", max_risk_per_trade_pct=2.0, max_daily_loss_pct=6.0, max_open_positions=3,
                 max_position_pct=50.0, min_price=2.0, min_reward_risk=1.5, no_new_entries_after="15:30")


def ticket(**kw):
    base = dict(symbol="MP", side="buy", qty=10, entry_type="stop", entry_price=50.0, stop_price=49.0,
                target_price=None, source="test", decision=DecisionRecord(setup="x", thesis="y"))
    base.update(kw)
    return OrderTicket(**base)


def test_size_by_risk():
    st = DeskState(equity=10_000, buying_power=10_000)
    # $200 risk / $1 per share = 200 shares, but 50% notional cap = 100 shares at $50
    assert size_position(50, 49, st, LIM) == 100
    # tight cap removed: risk binds
    assert size_position(10, 9, st, LIM) == 200


def test_clean_ticket_passes():
    st = DeskState(equity=10_000, buying_power=10_000, now=datetime(2026, 12, 7, 9, 35))
    assert check_ticket(ticket(qty=100), st, LIM) == []


def test_violations():
    st = DeskState(equity=10_000, buying_power=10_000, realized_pnl_today=-700,
                   open_positions=3, now=datetime(2026, 12, 7, 15, 45))
    v = " | ".join(check_ticket(ticket(qty=300, stop_price=51, side="sell_short"), st, LIM))
    for needle in ("short selling is disabled", "daily loss", "open positions", "no new entries",
                   "exceeds per-trade max"):
        assert needle in v, needle


def test_long_stop_above_entry_blocked():
    st = DeskState(equity=10_000, buying_power=10_000)
    assert any("below entry" in x for x in check_ticket(ticket(stop_price=51), st, LIM))


def test_reward_risk_floor():
    st = DeskState(equity=10_000, buying_power=10_000)
    assert any("reward:risk" in x for x in check_ticket(ticket(target_price=51.0), st, LIM))
    assert check_ticket(ticket(target_price=52.0), st, LIM) == []


def test_live_confirmation_phrase():
    t = ticket(qty=40)
    assert confirmation_phrase(t) == "BUY 40 MP"
    assert phrase_matches(t, " buy 40 mp ")
    assert not phrase_matches(t, "y")
    assert not phrase_matches(t, "BUY 400 MP")
