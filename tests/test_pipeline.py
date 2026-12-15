import pandas as pd

from desk.agents import AgentContext, ORBAgent
from desk.broker.paper import PaperBroker
from desk.data import session
from desk.models import DecisionRecord, OrderTicket
from desk.reports.pdf import render_pdf
from desk.risk import DeskState, RiskLimits
from desk.sim import synthetic_market

LIM = RiskLimits(name="t", max_risk_per_trade_pct=2.0, max_daily_loss_pct=6.0, max_open_positions=3,
                 max_position_pct=50.0, min_price=2.0, min_reward_risk=1.5, no_new_entries_after="15:30")


def test_orb_agent_cannot_see_the_future():
    bars = synthetic_market(6, 18, seed=3)
    day = sorted(set(next(iter(bars.values())).index.date))[-1]
    now = pd.Timestamp(day) + pd.Timedelta(hours=9, minutes=35)
    st = DeskState(10_000, 10_000, now=now.to_pydatetime())
    full = ORBAgent().propose(AgentContext(bars, day, now, st, LIM))
    cut = {s: df[df.index < now] for s, df in bars.items()}
    blind = ORBAgent().propose(AgentContext(cut, day, now, st, LIM))
    assert [t.symbol for t in full[0]] == [t.symbol for t in blind[0]]
    assert len(full[1]) == 6 and "reason" in full[1]
    for t in full[0]:
        assert t.stop_price < t.entry_price and t.decision.thesis and t.decision.signals


def test_paper_broker_stop_and_close():
    idx = pd.date_range("2026-12-01 09:35", periods=4, freq="min")
    bars = pd.DataFrame({"open": [10, 10.1, 10.3, 10.2], "high": [10.05, 10.3, 10.4, 10.3],
                         "low": [9.95, 10.05, 10.2, 10.1], "close": [10, 10.25, 10.3, 10.2]}, index=idx)
    t = OrderTicket(symbol="X", side="buy", qty=10, entry_type="stop", entry_price=10.1, stop_price=9.9,
                    target_price=None, source="a", decision=DecisionRecord(setup="s", thesis=""),
                    created_at="2026-12-01T09:35:00")
    f = PaperBroker(0).simulate(t, bars)
    assert [x.note for x in f] == ["entry", "close"] and f[0].price == 10.1 and f[1].price == 10.2
    t.stop_price = 10.15  # inside the entry bar's range -> conservative: stopped on the entry bar
    t.entry_price = 10.2
    f = PaperBroker(0).simulate(t, bars)
    assert [x.note for x in f] == ["entry", "stop"]


def test_pdf_renders(tmp_path):
    md = "# Title\n_sub_\n\n## Section\n\nSome **bold** text & a [link](https://example.com).\n\n" \
         "| a | b |\n|---|---|\n| 1 | 2 |\n\n- one\n- two\n\n> callout\n\n```\ncode\n```\n"
    out = render_pdf(md, tmp_path / "x.pdf")
    assert out.exists() and out.stat().st_size > 1000
