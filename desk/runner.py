"""The always-on desk: `desk run`, meant for a Linux machine under systemd (deploy/).

Every poll (default 60 s):
  crypto book    fetch new 1-minute candles (Coinbase public API), feed them to the paper book
                 (stops, targets, trailing and time stops), then let the crypto agent look at the
                 newest closed bar for each symbol.
  equities book  during the US session: refresh 1-minute bars (yfinance, delayed), feed the paper
                 book, and at 09:35 ET run the ORB agent with the options overlay.
  housekeeping   heartbeat file, daily reviews (Markdown + PDF), push notifications.

Safety
  - journal/HALT (desk halt) stops new entries; open positions are still managed to their exits.
  - Each book stops new entries for the day after its daily loss limit.
  - In live mode the runner only proposes: tickets wait for `desk approve` (typed phrase) and the
    MCP client. This loop never sends a live order.
"""

from __future__ import annotations

import json
import logging
import time
import traceback
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from .agents import AGENTS, AgentContext
from .agents.crypto_breakout import CryptoBreakoutAgent
from .broker.paper_book import PaperBook
from .config import active_limits, resolve, venue
from .crypto import update_store
from .journal import Journal
from .ledger import book_equity, book_state
from .notify import send
from .pipeline import gate_and_route, route_equity_ticket

ET = ZoneInfo("America/New_York")
log = logging.getLogger("desk")


def setup_logging(journal_root: Path) -> None:
    journal_root.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(journal_root / "runner.log", maxBytes=5_000_000, backupCount=5)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    log.addHandler(logging.StreamHandler())
    log.setLevel(logging.INFO)


class Runner:
    def __init__(self, cfg: dict, books: list[str] | None = None):
        self.cfg = cfg
        self.root = Path(cfg["_root"])
        self.j = Journal(resolve(cfg, "journal_dir"))
        rc = cfg["runner"]
        self.books = books or [b for b in ("crypto", "equities") if rc.get(b)]
        self.state_path = self.j.root / "runner_state.json"
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        slip = cfg["paper"]["slippage_bps"]
        self.book = {}
        if "crypto" in self.books:
            v = venue(cfg, "crypto")
            self.book["crypto"] = PaperBook("crypto", self.j, v["maker_bps"], v["taker_bps"], slip)
            self.crypto_agent = CryptoBreakoutAgent(cfg["agents"]["crypto_breakout"])
        if "equities" in self.books:
            self.book["equities"] = PaperBook("equities", self.j, 0.0, 0.0, slip)
            self.eq_bars: dict[str, pd.DataFrame] = {}

    # ------------------------------------------------------------- utilities
    def save_state(self):
        self.state_path.write_text(json.dumps(self.state, indent=2, default=str))

    def halted(self) -> bool:
        return (self.j.root / "HALT").exists()

    def heartbeat(self, now):
        eq = {b: book_equity(self.j, self.cfg, b, today=now.date()) for b in self.books}
        hb = {"at": now.isoformat(timespec="seconds"), "mode": self.cfg["mode"], "halted": self.halted(),
              "books": eq, "open": {b: self.book[b].n_open() for b in self.book}}
        (self.j.root / "heartbeat.json").write_text(json.dumps(hb, indent=2, default=str))

    def _announce(self, fills):
        for f in fills:
            what = f.contract or f.symbol
            send(self.cfg, f"[paper] {f.note} {what}", f"{f.side} {f.qty:g} @ {f.price:,.4f} ({f.source})",
                 tags="money_with_wings" if f.note == "entry" else "checkered_flag")

    def _daily_loss_hit(self, st, limits) -> bool:
        return st.realized_pnl_today <= -st.equity * limits.max_daily_loss_pct / 100

    # ------------------------------------------------------------- crypto
    def crypto_tick(self, now_utc: datetime):
        bc = self.cfg["books"]["crypto"]
        limits = active_limits(self.cfg, "crypto")
        book = self.book["crypto"]
        store = self.root / self.cfg["runner"]["crypto_store"]
        for sym in bc["symbols"]:
            try:
                bars = update_store(sym, store)
            except Exception as e:
                log.warning("crypto data %s: %s", sym, e)
                continue
            last_seen = pd.Timestamp(self.state.get(f"crypto_last_{sym}", bars.index[-1] - pd.Timedelta(minutes=1)))
            for ts, bar in bars[bars.index > last_seen].iterrows():
                self._announce(book.on_bar(sym, ts, bar))
            self.state[f"crypto_last_{sym}"] = bars.index[-1].isoformat()
            self.evaluate_crypto(sym, bars, bars.index[-1] + pd.Timedelta(minutes=1), limits)
        self.save_state()

    def evaluate_crypto(self, sym, bars, now, limits):
        book = self.book["crypto"]
        bm = self.crypto_agent.p["bar_minutes"]
        bar_key = f"crypto_eval_{sym}"
        latest_closed = pd.Timestamp(now).floor(f"{bm}min")
        if self.state.get(bar_key) == latest_closed.isoformat():
            return
        self.state[bar_key] = latest_closed.isoformat()
        if self.halted() or sym in book.open_symbols() or book.in_cooldown(sym, now):
            return
        open_notional = sum(p["qty"] * (p["entry_px"] or p["ticket"]["entry_price"]) for p in book.pos.values())
        st = book_state(self.j, self.cfg, "crypto", now, book.n_open(), open_notional)
        if self._daily_loss_hit(st, limits):
            return
        t, row = self.crypto_agent.evaluate(sym, bars, venue(self.cfg, "crypto"), st, limits, self.cfg["mode"])
        day = pd.Timestamp(now).date().isoformat()
        p = self.j.scans_dir / f"crypto_{day}.csv"
        pd.DataFrame([row]).to_csv(p, mode="a", header=not p.exists(), index=False)
        if t is not None:
            status = gate_and_route(t, st, limits, self.j, self.cfg, book if self.cfg["mode"] == "paper" else None)
            log.info("crypto %s -> %s", sym, status)

    # ------------------------------------------------------------- equities
    def _universe(self) -> list[str]:
        u = yaml.safe_load(open(self.root / self.cfg["runner"]["equities_universe"]))
        return sorted({s for th in u["themes"].values() for s in th["tickers"]})

    def equities_tick(self, now_et: datetime):
        if now_et.weekday() >= 5 or not (now_et.time() >= datetime.strptime("09:30", "%H:%M").time()
                                         and now_et.time() < datetime.strptime("16:00", "%H:%M").time()):
            return
        from .data import fetch_yfinance

        syms = self._universe()
        today = now_et.date().isoformat()
        if self.state.get("eq_hist_day") != today:          # once a day: 8 sessions of history for ORB
            self.eq_bars = fetch_yfinance(syms, period="8d", interval="1m")
            self.state["eq_hist_day"] = today
        else:                                                 # every poll: refresh today's bars
            fresh = fetch_yfinance(syms, period="1d", interval="1m")
            for s, df in fresh.items():
                old = self.eq_bars.get(s)
                self.eq_bars[s] = df if old is None else pd.concat([old, df])[lambda x: ~x.index.duplicated(keep="last")]
        book = self.book["equities"]
        for s, df in self.eq_bars.items():
            seen = pd.Timestamp(self.state.get(f"eq_last_{s}", f"{today} 09:29"))
            done = df[(df.index > seen) & (df.index < pd.Timestamp(now_et.replace(tzinfo=None)).floor("min"))]
            for ts, bar in done.iterrows():
                self._announce(book.on_bar(s, ts, bar))
            if len(done):
                self.state[f"eq_last_{s}"] = done.index[-1].isoformat()

        orb_cfg = self.cfg["agents"]["orb"]
        decide_at = (datetime.strptime("09:30", "%H:%M") + pd.Timedelta(minutes=orb_cfg["opening_range_minutes"])).time()
        if self.state.get("orb_day") != today and now_et.time() >= decide_at and not self.halted():
            self.state["orb_day"] = today
            self.run_orb(pd.Timestamp(today), pd.Timestamp(f"{today} {decide_at}"))
        self.save_state()

    def run_orb(self, day, now):
        limits = active_limits(self.cfg, "equities")
        book = self.book["equities"]
        st = book_state(self.j, self.cfg, "equities", now, book.n_open())
        if self._daily_loss_hit(st, limits):
            return
        agent = AGENTS["orb"](self.cfg["agents"]["orb"])
        tickets, scan = agent.propose(AgentContext(self.eq_bars, day.date(), now, st, limits, mode=self.cfg["mode"]))
        self.j.save_scan(f"{agent.name}_{day.date()}", scan)
        chain_fn, vol_fn = self._option_sources()
        for t in tickets:
            spot = float(self.eq_bars[t.symbol][self.eq_bars[t.symbol].index < now]["close"].iloc[-1])
            status = route_equity_ticket(t, st, limits, self.j, self.cfg, book if self.cfg["mode"] == "paper" else None,
                                         chain_fn, vol_fn, spot)
            if status == "submitted":
                st.open_positions += 1
            log.info("orb %s -> %s", t.symbol, status)

    def _option_sources(self):
        from .data import daily_bars, fetch_option_chain_yf
        from .pricing.vol import forecast_vol

        def chain_fn(sym, now):
            return fetch_option_chain_yf(sym, now, max_dte=self.cfg["agents"]["options_overlay"]["max_dte"])

        def vol_fn(sym, now):
            df = self.eq_bars[sym]
            hist = df[df.index < pd.Timestamp(now).normalize()]
            return forecast_vol(hist, daily_bars(hist))

        return chain_fn, vol_fn

    # ------------------------------------------------------------- reports
    def reports(self, now_utc: datetime, now_et: datetime):
        from .cli import build_review

        rc = self.cfg["runner"]
        jobs = []
        if "crypto" in self.books and now_utc.strftime("%H:%M") >= rc["daily_report_utc"]:
            jobs.append(("crypto", (now_utc - pd.Timedelta(days=1)).date().isoformat(), "rep_crypto"))
        if "equities" in self.books and now_et.weekday() < 5 and now_et.strftime("%H:%M") >= rc["equities_report_et"]:
            jobs.append(("equities", now_et.date().isoformat(), "rep_eq"))
        for bookname, day, key in jobs:
            if self.state.get(key) == day:
                continue
            self.state[key] = day
            out = resolve(self.cfg, "reports_dir") / f"{bookname}_{day}"
            try:
                _, pdf = build_review(self.j, self.cfg, out, f"{bookname.title()} book: {day}",
                                      f"{self.cfg['mode']} · daily review", since=day, until=day, book=bookname)
                e = book_equity(self.j, self.cfg, bookname)
                send(self.cfg, f"{bookname} review {day}", f"Equity ${e['equity']:,.2f}. Report: {pdf}", tags="page_facing_up")
            except Exception as ex:
                log.warning("report %s failed: %s", bookname, ex)
        self.save_state()

    # ------------------------------------------------------------- main loop
    def tick(self):
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        now_et = datetime.now(ET)
        if "crypto" in self.books:
            self.crypto_tick(now_utc)
        if "equities" in self.books:
            self.equities_tick(now_et)
        self.reports(now_utc, now_et)
        self.heartbeat(now_utc)

    def run(self, once: bool = False):
        setup_logging(self.j.root)
        log.info("runner start: mode=%s books=%s", self.cfg["mode"], self.books)
        send(self.cfg, "Desk runner started", f"mode {self.cfg['mode']}, books {', '.join(self.books)}", tags="rocket")
        errors = 0
        while True:
            t0 = time.time()
            try:
                self.tick()
                errors = 0
            except Exception as e:
                errors += 1
                log.error("tick failed: %s\n%s", e, traceback.format_exc())
                if errors in (1, 10, 100):
                    send(self.cfg, "Desk runner error", f"{type(e).__name__}: {e} (x{errors})", tags="rotating_light", priority="high")
            if once:
                break
            time.sleep(max(5.0, self.cfg["runner"]["poll_seconds"] - (time.time() - t0)))
