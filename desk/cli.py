"""Command line for the desk.  Run `desk -h` or `python -m desk.cli -h`.

  desk demo                      synthetic equities week: ORB -> options overlay -> gate -> paper book -> review
  desk backtest-crypto           crypto breakout agent bar by bar (synthetic, or your stored candles)
  desk run                       the always-on loop (crypto 24/7 + equities session); see deploy/
  desk status | halt | resume    heartbeat and books; stop/allow new entries
  desk fetch-crypto              download 1-minute candles from Coinbase's public API
  desk price-option              American option price, Greeks, implied vol, early-exercise boundary
  desk scan --bars DIR           run the ORB agent on saved 1-min bars, risk-check, save tickets
  desk approve                   approve/decline pending tickets (live: typed confirmation, then MCP queue)
  desk plan                      write YOUR pre-trade plan (so your trades get R-multiples and a decision record)
  desk import-robinhood CSV      import your fills from a Robinhood account activity report
  desk record-fill ...           journal a live fill reported back by the MCP client
  desk analyze                   scoreboard: you vs. each agent
  desk report review|trade|docs  Markdown + PDF reports
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .agents import AGENTS, AgentContext
from .analysis.metrics import summary_table
from .analysis.roundtrips import build_roundtrips
from .approval import request_approval
from .broker.paper import PaperBroker
from .broker.paper_book import PaperBook
from .broker.robinhood_mcp import export_to_queue, record_fill
from .config import active_limits, load_config, resolve, venue
from .data import daily_bars, load_bars_dir, session
from .journal import Journal
from .ledger import book_equity, book_state
from .models import DecisionRecord, OrderTicket
from .pipeline import gate_and_route, route_equity_ticket
from .reports.figures import run_plot_scripts, write_figure_data
from .reports.markdown import review_md, trade_card_md
from .reports.pdf import render_pdf
from .risk import check_ticket, size_position


# ---------------------------------------------------------------- helpers
def _journal(cfg, override=None) -> Journal:
    return Journal(Path(override) if override else resolve(cfg, "journal_dir"))


def _trades(j: Journal, since=None, until=None, source=None, book=None):
    tickets = {t.id: t for t in j.tickets()}
    trades = build_roundtrips(j.fills(), tickets)
    if since:
        trades = trades[pd.to_datetime(trades["exit_time"]) >= pd.Timestamp(since)]
    if until:
        trades = trades[pd.to_datetime(trades["exit_time"]) < pd.Timestamp(until) + pd.Timedelta(days=1)]
    if source:
        trades = trades[trades["source"] == source]
    if book:
        trades = trades[trades["book"] == book]
    return trades.reset_index(drop=True), tickets


def build_review(j: Journal, cfg, out_dir: Path, title: str, subtitle: str, since=None, until=None,
                 bars=None, synthetic=False, book=None) -> tuple[Path, Path]:
    root = Path(cfg["_root"])
    trades, tickets = _trades(j, since, until, book=book)
    fig_csv_dir = root / "data" / "figures"
    fig_csv_dir.mkdir(parents=True, exist_ok=True)
    for old in list(fig_csv_dir.glob("*.csv")):
        if not old.name.startswith("pinn_"):
            old.unlink()
    names = write_figure_data(trades, fig_csv_dir, bars=bars, tickets=tickets)
    run_plot_scripts(root, names)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "figures").mkdir(exist_ok=True)
    figures = {}
    for n in names:
        src = root / "reports" / "figures" / f"{n}.png"
        if src.exists():
            shutil.copy(src, out_dir / "figures" / src.name)
            figures[n] = f"figures/{src.name}"
    scans = {}
    for p in sorted(j.scans_dir.glob("*.csv")):
        day = p.stem.split("_")[-1]
        if (since and day < str(since)) or (until and day > str(until)):
            continue
        if book == "crypto" and not p.stem.startswith("crypto"):
            continue
        if book == "equities" and p.stem.startswith("crypto"):
            continue
        scans[p.stem] = pd.read_csv(p)
    md = review_md(trades, tickets, scans, figures, title, subtitle, synthetic=synthetic)
    md_path = out_dir / "review.md"
    md_path.write_text(md)
    pdf_path = render_pdf(md, out_dir / "review.pdf", base_dir=out_dir)
    return md_path, pdf_path


def _fresh_journal(cfg, name) -> Journal:
    root = Path(cfg["_root"]) / "journal" / name
    if root.exists():
        shutil.rmtree(root)
    return Journal(root)


def _paper_only(cfg):
    cfg["mode"] = "paper"
    cfg["paper"]["auto_approve"] = True
    cfg["llm_reviewer"]["enabled"] = False


# ---------------------------------------------------------------- simulations
def cmd_demo(args, cfg):
    """Synthetic equities week through the same pipeline the runner uses."""
    from .pricing.vol import forecast_vol
    from .sim import synthetic_chain, synthetic_market

    _paper_only(cfg)
    j = _fresh_journal(cfg, "demo")
    limits = active_limits(cfg, "equities")
    bars = synthetic_market(n_symbols=12, days=15 + args.days, seed=args.seed)
    days = sorted(set(next(iter(bars.values())).index.date))[-args.days:]
    agent = AGENTS["orb"]({**cfg["agents"]["orb"], "bearish": "signal"})
    book = PaperBook("equities", j, 0.0, 0.0, cfg["paper"]["slippage_bps"], autosave=False)
    rng = np.random.default_rng(args.seed + 1)

    def vol_fn(sym, ts):
        hist = bars[sym][bars[sym].index < pd.Timestamp(ts).normalize()]
        return forecast_vol(hist, daily_bars(hist))

    def chain_fn(sym, ts):
        spot = float(bars[sym]["close"].asof(pd.Timestamp(ts) - pd.Timedelta(minutes=1)))
        iv = vol_fn(sym, ts)["forecast"] * rng.uniform(0.7, 1.4)     # market sometimes cheap, sometimes rich
        return synthetic_chain(sym, spot, ts, iv, seed=int(rng.integers(1e6)))

    for d in days:
        now = pd.Timestamp(d) + pd.Timedelta(hours=9, minutes=30 + cfg["agents"]["orb"]["opening_range_minutes"])
        upto = {s: df[df.index < pd.Timestamp(d) + pd.Timedelta(days=1)] for s, df in bars.items()}
        st = book_state(j, cfg, "equities", now, book.n_open())
        tickets, scan = agent.propose(AgentContext(upto, d, now, st, limits, mode="paper"))
        j.save_scan(f"{agent.name}_{d}", scan)
        for t in tickets:
            spot = float(bars[t.symbol]["close"].asof(now - pd.Timedelta(minutes=1)))
            if route_equity_ticket(t, st, limits, j, cfg, book, chain_fn, vol_fn, spot) == "submitted":
                st.open_positions += 1
        # a stand-in "discretionary trader" so the you-vs-agent comparison has two sides
        sym = rng.choice(list(bars))
        sb = session(bars[sym], d)
        k = int(rng.integers(30, 200))
        entry = float(sb["close"].iloc[k])
        stop = round(entry * (1 - rng.uniform(0.01, 0.025)), 2)
        st_h = book_state(j, cfg, "equities", sb.index[k], book.n_open())
        t = OrderTicket(symbol=sym, side="buy", qty=size_position(entry, stop, st_h, limits), entry_type="market",
                        entry_price=entry, stop_price=stop, target_price=round(entry + 2 * (entry - stop), 2),
                        source="human-demo", mode="paper", created_at=sb.index[k].isoformat(timespec="seconds"),
                        exits={"flatten_at": "15:55"},
                        decision=DecisionRecord(setup="discretionary pullback (demo)",
                                                thesis=f"Synthetic stand-in for a discretionary entry in {sym} at {sb.index[k]:%H:%M}.",
                                                invalidation=f"Stop {stop:.2f}", targets="2R target"))
        gate_and_route(t, st_h, limits, j, cfg, book)
        sess = {s: session(df, d) for s, df in bars.items()}
        for ts in next(iter(sess.values())).index:
            for s, df in sess.items():
                book.on_bar(s, ts, df.loc[ts])
    book.save()
    out = Path(cfg["_root"]) / "reports" / "out" / "demo"
    md, pdf = build_review(j, cfg, out, "Desk review: demo week (equities + options overlay)",
                           f"Paper session on synthetic data, {days[0]} to {days[-1]}", bars=bars,
                           synthetic="On generated 'in play' days the trend follows the opening candle, so the ORB "
                                     "rule works here by construction. Option chains are model-priced at a random "
                                     "0.7-1.4x the forecast vol.")
    trades, _ = _trades(j)
    print(summary_table(trades).to_string(index=False))
    print(f"\nequities book: {book_equity(j, cfg, 'equities')}")
    print(f"review: {md}\n        {pdf}")


def cmd_backtest_crypto(args, cfg):
    """Run the crypto agent and the paper book bar by bar, exactly as the live runner would."""
    from .agents.crypto_breakout import CryptoBreakoutAgent

    _paper_only(cfg)
    j = _fresh_journal(cfg, "backtest-crypto")
    if args.synthetic:
        from .sim import synthetic_crypto
        data = synthetic_crypto(days=args.days, seed=args.seed)
    else:
        src = Path(args.data or Path(cfg["_root"]) / cfg["runner"]["crypto_store"])
        data = {p.stem: pd.read_csv(p, parse_dates=["timestamp"]).set_index("timestamp") for p in sorted(src.glob("*.csv"))}
        if args.days:
            data = {s: df[df.index >= df.index[-1] - pd.Timedelta(days=args.days)] for s, df in data.items()}
    if args.venue:
        cfg["books"]["crypto"]["venue"] = args.venue
    v = venue(cfg, "crypto")
    limits = active_limits(cfg, "crypto")
    agent = CryptoBreakoutAgent(cfg["agents"]["crypto_breakout"])
    book = PaperBook("crypto", j, v["maker_bps"], v["taker_bps"], cfg["paper"]["slippage_bps"], autosave=False)
    bm = agent.p["bar_minutes"]
    warm = (max(agent.p["lookback"], agent.p["ema_len"], agent.p["atr_len"]) + 3) * bm
    rows = []
    idx = next(iter(data.values())).index
    for i, ts in enumerate(idx):
        for sym, df in data.items():
            if ts not in df.index:
                continue
            book.on_bar(sym, ts, df.loc[ts])
            now = ts + pd.Timedelta(minutes=1)
            if i < warm or now.minute % bm or sym in book.open_symbols() or book.in_cooldown(sym, now):
                continue
            notional = sum(p["qty"] * (p["entry_px"] or p["ticket"]["entry_price"]) for p in book.pos.values())
            st = book_state(j, cfg, "crypto", now, book.n_open(), notional)
            if st.realized_pnl_today <= -st.equity * limits.max_daily_loss_pct / 100:
                continue
            t, row = agent.evaluate(sym, df[df.index <= ts].tail(warm + bm * 5), v, st, limits, "paper")
            rows.append(row)
            if t is not None:
                gate_and_route(t, st, limits, j, cfg, book)
    book.save()
    pd.DataFrame(rows).to_csv(j.scans_dir / f"crypto_{idx[-1].date()}.csv", index=False)
    out = Path(cfg["_root"]) / "reports" / "out" / "backtest-crypto"
    label = "synthetic data" if args.synthetic else f"stored candles ({', '.join(data)})"
    md, pdf = build_review(j, cfg, out, f"Crypto breakout backtest: {cfg['books']['crypto']['venue']} fees",
                           f"Bar-by-bar paper book on {label}, {idx[0].date()} to {idx[-1].date()}",
                           bars=data, book="crypto",
                           synthetic=("The generated prices are a martingale with volatility regimes and no momentum: "
                                      "there is no edge to find, so the result shows what fees and slippage cost.")
                           if args.synthetic else False)
    trades, _ = _trades(j, book="crypto")
    if not trades.empty:
        print(summary_table(trades).to_string(index=False))
        fees = j.fills()["fees"].sum()
        print(f"fees paid: ${fees:,.2f}")
    print(f"crypto book: {book_equity(j, cfg, 'crypto')}")
    print(f"review: {md}\n        {pdf}")


# ---------------------------------------------------------------- always-on
def cmd_run(args, cfg):
    from .runner import Runner

    books = args.books.split(",") if args.books else None
    Runner(cfg, books).run(once=args.once)


def cmd_halt(args, cfg):
    j = _journal(cfg)
    (j.root / "HALT").write_text(f"{datetime.now().isoformat(timespec='seconds')} {args.reason}\n")
    j.log_event("halt", reason=args.reason)
    print("HALT set: no new entries; open positions are still managed to their exits. `desk resume` to clear.")


def cmd_resume(args, cfg):
    j = _journal(cfg)
    (j.root / "HALT").unlink(missing_ok=True)
    j.log_event("resume")
    print("HALT cleared.")


def cmd_status(args, cfg):
    j = _journal(cfg)
    hb = j.root / "heartbeat.json"
    if hb.exists():
        d = json.loads(hb.read_text())
        age = (datetime.now(timezone.utc).replace(tzinfo=None) - datetime.fromisoformat(d["at"])).total_seconds()
        print(f"runner heartbeat {age:.0f}s ago ({'OK' if age < 3 * cfg['runner']['poll_seconds'] else 'STALE'})")
    else:
        print("no heartbeat yet (runner not started?)")
    print("HALTED" if (j.root / "HALT").exists() else "accepting new entries")
    for b in cfg["books"]:
        e = book_equity(j, cfg, b, today=datetime.now().date())
        bk = j.root / "books" / f"{b}.json"
        n = len(json.loads(bk.read_text())["positions"]) if bk.exists() else 0
        print(f"{b:9s} equity ${e['equity']:,.2f} (start ${e['start']:,.2f}, realized {e['realized']:+,.2f}, "
              f"today {e['realized_today']:+,.2f}, {e['trades']} trades, {n} open/pending)")
    pend = j.tickets(status="pending")
    if pend:
        print(f"{len(pend)} ticket(s) waiting for `desk approve`")


def cmd_fetch_crypto(args, cfg):
    from .crypto import fetch_coinbase

    store = Path(cfg["_root"]) / cfg["runner"]["crypto_store"]
    store.mkdir(parents=True, exist_ok=True)
    end = datetime.now(timezone.utc).replace(second=0, microsecond=0, tzinfo=None)
    for sym in (args.symbols.split(",") if args.symbols else cfg["books"]["crypto"]["symbols"]):
        try:
            df = fetch_coinbase(sym, end - timedelta(days=args.days), end)
        except OSError as e:
            sys.exit(f"Could not download {sym} from Coinbase ({e}). Check your internet connection and try again.")
        df.rename_axis("timestamp").to_csv(store / f"{sym}.csv")
        print(f"{sym}: {len(df)} bars -> {store / (sym + '.csv')}")


def cmd_price_option(args, cfg):
    from .pricing.american import american_greeks, american_implied_vol, exercise_boundary_now
    from .pricing.black_scholes import bs_price

    T = args.days / 365
    if args.price is not None:
        vol = american_implied_vol(args.price, args.S, args.K, T, args.r, kind=args.kind)
        print(f"implied vol (American): {vol:.4f}")
    else:
        vol = args.vol
    g = american_greeks(args.S, args.K, T, args.r, vol, kind=args.kind)
    print(f"American {args.kind}: {g['price']:.4f}   European: {float(bs_price(args.S, args.K, T, args.r, vol, kind=args.kind)):.4f}")
    print(f"delta {g['delta']:.4f}  gamma {g['gamma']:.5f}  theta/day {g['theta']:.4f}  vega/vol-pt {g['vega']:.4f}")
    if args.kind == "put":
        print(f"early-exercise boundary today S* = {exercise_boundary_now(args.K, T, args.r, vol):.4f}")


# ---------------------------------------------------------------- manual workflow
def cmd_scan(args, cfg):
    j = _journal(cfg)
    limits = active_limits(cfg, "equities")
    bars = load_bars_dir(args.bars)
    day = pd.Timestamp(args.date).date() if args.date else max(next(iter(bars.values())).index.date)
    hh, mm = args.time.split(":")
    now = pd.Timestamp(day) + pd.Timedelta(hours=int(hh), minutes=int(mm))
    st = book_state(j, cfg, "equities", now)
    agent = AGENTS[args.agent](cfg["agents"][args.agent])
    tickets, scan = agent.propose(AgentContext(bars, day, now, st, limits, mode=cfg["mode"]))
    p = j.save_scan(f"{agent.name}_{day}", scan)
    print(scan.to_string(index=False))
    print(f"\nscan saved: {p}")
    for t in tickets:
        v = check_ticket(t, st, limits)
        t.risk_notes, t.status = v, ("blocked" if v else "pending")
        j.save_ticket(t)
        j.log_event("risk_check", ticket=t.id, passed=not v, violations=v)
        print(f"{t.id}  {t.side} {t.qty} {t.symbol} @ {t.entry_price}  stop {t.stop_price}  -> "
              + ("pending approval" if not v else "BLOCKED: " + "; ".join(v)))


def cmd_approve(args, cfg):
    j = _journal(cfg)
    pending = j.tickets(status="pending")
    if not pending:
        print("no pending tickets")
    for t in pending:
        try:
            ok = request_approval(t, j, cfg)
        except RuntimeError as e:
            sys.exit(str(e))
        if ok and t.mode == "live":
            print("queued for MCP client:", export_to_queue(t, j))
        elif ok:
            print(f"approved (paper): {t.side} {t.qty} {t.contract or t.symbol}  {t.id}")


def cmd_paper_fill(args, cfg):
    j = _journal(cfg)
    bars = load_bars_dir(args.bars)
    broker = PaperBroker(cfg["paper"]["slippage_bps"])
    for t in j.tickets(status="approved"):
        if t.mode != "paper" or t.symbol not in bars or t.asset_type != "equity":
            continue
        fills = broker.simulate(t, session(bars[t.symbol], pd.Timestamp(t.created_at).date()))
        for f in fills:
            f.book = t.book
        j.add_fills(fills)
        t.status = "filled" if fills else "expired"
        j.save_ticket(t)
        print(t.id, t.symbol, t.status, [f"{f.note}@{f.price}" for f in fills])


def cmd_plan(args, cfg):
    j = _journal(cfg)
    ask = lambda q, d="": input(f"{q}{' [' + d + ']' if d else ''}: ").strip() or d
    sym = ask("Symbol").upper()
    side = ask("Side (buy / sell_short)", "buy")
    entry = float(ask("Planned entry price"))
    stop = float(ask("Stop price"))
    tgt = ask("Target price (blank = none)")
    setup = ask("Setup name (e.g. ORB, VWAP reclaim, news momentum)")
    thesis = ask("Thesis: why this trade, in one or two sentences")
    inval = ask("Invalidation: what proves you wrong")
    book = ask("Book (equities / crypto)", "equities")
    limits = active_limits(cfg, book)
    now = datetime.now()
    st = book_state(j, cfg, book, now)
    qty_s = ask("Quantity", str(size_position(entry, stop, st, limits, fractional=book == "crypto")))
    t = OrderTicket(symbol=sym, side=side, qty=float(qty_s), entry_type="market", entry_price=entry, stop_price=stop,
                    target_price=float(tgt) if tgt else None, source="human", mode=cfg["mode"], book=book,
                    asset_type="crypto" if book == "crypto" else "equity",
                    decision=DecisionRecord(setup=setup, thesis=thesis, invalidation=inval))
    v = check_ticket(t, st, limits)
    t.risk_notes = v
    t.status = "planned"
    j.save_ticket(t)
    j.log_event("human_plan", ticket=t.id, violations=v)
    print(f"plan saved: {t.id}  risk ${t.risk_dollars:,.2f}")
    if v:
        print("risk gate says:\n  - " + "\n  - ".join(v))


def cmd_import_robinhood(args, cfg):
    from .importers.robinhood_csv import link_plans, parse_activity_csv

    j = _journal(cfg)
    fills = parse_activity_csv(args.csv, source=args.source)
    existing = j.fills()
    new = [f for f in fills if f.fill_id not in set(existing["fill_id"])]
    for f in new:
        f.book = "equities"
    used = set(existing["ticket_id"]) - {""}
    linked = link_plans(new, [t for t in j.tickets(source="human") if t.id not in used])
    n = j.add_fills(new)
    j.log_event("import_robinhood", file=str(args.csv), fills=n, linked=linked)
    print(f"imported {n} new fills ({len(fills) - n} already present), linked {linked} to your plans")


def cmd_record_fill(args, cfg):
    j = _journal(cfg)
    f = record_fill(j, args.ticket, args.price, args.qty, side=args.side or "", time=args.time or "", note=args.note)
    print("recorded", f.fill_id)


def cmd_analyze(args, cfg):
    j = _journal(cfg)
    trades, tickets = _trades(j, args.since, args.until, args.source, args.book)
    if trades.empty:
        print("no closed trades yet")
        return
    pd.set_option("display.width", 160)
    print(summary_table(trades, "source").to_string(index=False))
    if (trades["setup"] != "").any():
        print()
        print(summary_table(trades[trades["setup"] != ""], "setup").to_string(index=False))
    names = write_figure_data(trades, Path(cfg["_root"]) / "data" / "figures", tickets=tickets)
    print("figure data written:", ", ".join(names))


def cmd_report(args, cfg):
    root = Path(cfg["_root"])
    if args.what == "docs":
        src = root / "docs" / "research"
        dst = root / "docs" / "pdf"
        for p in sorted(src.glob("*.md")):
            out = render_pdf(p.read_text(), dst / f"{p.stem}.pdf", base_dir=p.parent)
            print("wrote", out)
        guide = root / "GETTING_STARTED.md"
        if guide.exists():
            print("wrote", render_pdf(guide.read_text(), dst / "getting-started.pdf", base_dir=root))
        return
    j = _journal(cfg)
    if args.what == "review":
        stamp = args.until or args.since or datetime.now().date().isoformat()
        out = resolve(cfg, "reports_dir") / f"review_{args.book or 'all'}_{stamp}"
        title = args.title or f"Desk review: {args.since or 'all'} to {args.until or 'today'}"
        md, pdf = build_review(j, cfg, out, title, f"{cfg['mode']} desk", args.since, args.until, book=args.book)
        print("wrote", md, "\n     ", pdf)
    elif args.what == "trade":
        trades, tickets = _trades(j)
        row = trades[(trades["trade_id"] == args.id) | (trades["ticket_id"] == args.id)]
        if row.empty:
            sys.exit(f"no closed trade with id {args.id}")
        tr = next(row.itertuples())
        md = f"# Trade {tr.trade_id}: {tr.instrument}\n_{tr.source} · {pd.Timestamp(tr.entry_time):%Y-%m-%d}_\n\n" + \
             trade_card_md(tr, tickets.get(tr.ticket_id), level="##")
        out = resolve(cfg, "reports_dir") / "trades"
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{tr.trade_id}.md").write_text(md)
        print("wrote", render_pdf(md, out / f"{tr.trade_id}.pdf"))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="desk", description="Traders Desk")
    ap.add_argument("--config", help="path to desk.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("demo", help="synthetic equities week with the options overlay")
    p.add_argument("--days", type=int, default=5)
    p.add_argument("--seed", type=int, default=11)

    p = sub.add_parser("backtest-crypto", help="crypto agent + paper book, bar by bar")
    p.add_argument("--synthetic", action="store_true", help="use generated data (no network needed)")
    p.add_argument("--data", help="directory of SYMBOL.csv 1-minute candles (default: runner.crypto_store)")
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--seed", type=int, default=21)
    p.add_argument("--venue", help="override the fee venue (kraken_pro, coinbase_advanced_us, robinhood_crypto, alpaca)")

    p = sub.add_parser("run", help="always-on loop")
    p.add_argument("--books", help="comma list: crypto,equities (default from config)")
    p.add_argument("--once", action="store_true", help="one iteration, then exit")

    p = sub.add_parser("halt", help="stop new entries")
    p.add_argument("--reason", default="manual")
    sub.add_parser("resume", help="allow new entries again")
    sub.add_parser("status", help="heartbeat, books, pending approvals")

    p = sub.add_parser("fetch-crypto", help="download 1-minute candles from Coinbase")
    p.add_argument("--symbols")
    p.add_argument("--days", type=int, default=7)

    p = sub.add_parser("price-option", help="American option calculator")
    p.add_argument("--S", type=float, required=True)
    p.add_argument("--K", type=float, required=True)
    p.add_argument("--days", type=float, required=True, help="calendar days to expiry")
    p.add_argument("--r", type=float, default=0.045)
    p.add_argument("--vol", type=float, default=0.5)
    p.add_argument("--price", type=float, help="market price -> solve implied vol first")
    p.add_argument("--kind", choices=["call", "put"], default="put")

    p = sub.add_parser("scan", help="run an agent on saved bars")
    p.add_argument("--bars", required=True, help="directory of SYMBOL.csv 1-min bars")
    p.add_argument("--agent", default="orb", choices=sorted(AGENTS))
    p.add_argument("--date")
    p.add_argument("--time", default="09:35")

    sub.add_parser("approve", help="approve or decline pending tickets")

    p = sub.add_parser("paper-fill", help="fill approved paper stock tickets against bars")
    p.add_argument("--bars", required=True)

    sub.add_parser("plan", help="record your own pre-trade plan")

    p = sub.add_parser("import-robinhood", help="import a Robinhood account activity CSV")
    p.add_argument("csv")
    p.add_argument("--source", default="human")

    p = sub.add_parser("record-fill", help="journal a live fill")
    p.add_argument("--ticket", required=True)
    p.add_argument("--price", type=float, required=True)
    p.add_argument("--qty", type=float, required=True)
    p.add_argument("--note", default="entry", choices=["entry", "stop", "target", "close", "trail", "time", "manual"])
    p.add_argument("--side")
    p.add_argument("--time")

    p = sub.add_parser("analyze", help="scoreboard")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--source")
    p.add_argument("--book")

    p = sub.add_parser("report", help="Markdown/PDF reports")
    p.add_argument("what", choices=["review", "trade", "docs"])
    p.add_argument("--id", help="trade id (T0001) or ticket id, for 'trade'")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--book")
    p.add_argument("--title")

    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    {"demo": cmd_demo, "backtest-crypto": cmd_backtest_crypto, "run": cmd_run, "halt": cmd_halt,
     "resume": cmd_resume, "status": cmd_status, "fetch-crypto": cmd_fetch_crypto, "price-option": cmd_price_option,
     "scan": cmd_scan, "approve": cmd_approve, "paper-fill": cmd_paper_fill, "plan": cmd_plan,
     "import-robinhood": cmd_import_robinhood, "record-fill": cmd_record_fill, "analyze": cmd_analyze,
     "report": cmd_report}[args.cmd](args, cfg)


if __name__ == "__main__":
    main()
