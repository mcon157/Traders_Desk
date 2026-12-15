"""Stateful paper book for the always-on runner (and for bar-by-bar backtests).

The same code runs in backtests and live paper trading: feed it bars one at a time with
on_bar(); it fills pending entries, applies stops, targets, trailing stops, time stops and
end-of-session flattening, charges venue fees and slippage, writes fills to the journal and
saves its state so a restart resumes open positions.

Fill assumptions (deliberately conservative):
- stop entries fill at the trigger or a gap-through open; market entries at the next bar's open
- a stop inside the same bar as the entry counts as hit; stop beats target inside one bar
- options are marked with the American model at the entry IV (sticky strike) and exit at
  model value minus half the entry spread, when the *underlying* hits its stop or target
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..journal import Journal
from ..models import Fill, OrderTicket
from ..pricing.american import american_price

TAKER, MAKER = "taker", "maker"


class PaperBook:
    def __init__(self, name: str, journal: Journal, maker_bps: float = 0.0, taker_bps: float = 0.0,
                 slippage_bps: float = 5.0, state_path=None, autosave: bool = True):
        self.name = name
        self.autosave = autosave
        self.journal = journal
        self.fee = {MAKER: maker_bps / 1e4, TAKER: taker_bps / 1e4}
        self.slip = slippage_bps / 1e4
        self.path = Path(state_path) if state_path else journal.root / "books" / f"{name}.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.pos: dict[str, dict] = {}
        self.cooldown: dict[str, str] = {}
        self.load()

    # ---------------------------------------------------------------- state
    def load(self):
        if self.path.exists():
            d = json.loads(self.path.read_text())
            self.pos, self.cooldown = d.get("positions", {}), d.get("cooldown", {})

    def save(self):
        self.path.write_text(json.dumps({"positions": self.pos, "cooldown": self.cooldown}, indent=2, default=str))

    def open_symbols(self) -> set:
        return {p["ticket"]["symbol"] for p in self.pos.values()}

    def n_open(self) -> int:
        return sum(1 for p in self.pos.values() if p["status"] == "open")

    # ---------------------------------------------------------------- orders
    def submit(self, t: OrderTicket):
        self.pos[t.id] = {"ticket": t.to_dict(), "status": "pending", "qty": t.qty, "stop": t.stop_price,
                          "target": t.target_price, "entry_px": None, "opened_at": None, "hw": None, "lw": None}
        self.save()

    def _fill(self, p, ts, side, px, note, liquidity) -> Fill:
        t = p["ticket"]
        mult = t.get("multiplier", 1)
        fees = round(abs(px * p["qty"] * mult) * self.fee[liquidity], 4)
        opt = t.get("asset_type") == "option"
        side_map = {"buy": "BTO", "sell": "STC"} if opt else {}
        return Fill(symbol=t["symbol"], side=side_map.get(side, side), qty=p["qty"], price=round(px, 6),
                    time=pd.Timestamp(ts).isoformat(), source=t["source"], broker="paper", ticket_id=t["id"],
                    asset_type=t.get("asset_type", "equity"), contract=t.get("contract", ""), fees=fees,
                    note=note, book=self.name)

    def _adj(self, px, buying):
        return px * (1 + self.slip) if buying else px * (1 - self.slip)

    def _option_value(self, t, S, ts):
        ex = t["exits"]
        exp = pd.Timestamp(ex["expiry"]) + pd.Timedelta(hours=16)
        T = max((exp - pd.Timestamp(ts)).total_seconds() / (365 * 24 * 3600), 1e-6)
        v = american_price(S, ex["strike"], T, ex.get("risk_free", 0.045), ex["iv_entry"], kind=ex["kind"], steps=150)
        return v * (1 - ex.get("spread_pct", 0.05) / 2)

    # ---------------------------------------------------------------- the bar loop
    def on_bar(self, symbol: str, ts, bar) -> list[Fill]:
        """bar: mapping with open/high/low/close (and optionally atr). Returns fills generated."""
        ts = pd.Timestamp(ts)
        out = []
        for pid in list(self.pos):
            p = self.pos[pid]
            t = p["ticket"]
            if t["symbol"] != symbol or ts < pd.Timestamp(t["created_at"]):
                continue
            ex = t.get("exits", {})
            long = t["side"] == "buy"
            is_opt = t.get("asset_type") == "option"
            entry_bar = False

            if p["status"] == "pending":
                expire = ex.get("expire_min")
                if expire and ts > pd.Timestamp(t["created_at"]) + pd.Timedelta(minutes=expire):
                    del self.pos[pid]
                    self.journal.log_event("entry_expired", ticket=t["id"], book=self.name)
                    continue
                e, et = t["entry_price"], t["entry_type"]
                if is_opt:
                    hit, px, liq = True, e, TAKER          # limit at the ask: assume filled
                elif et == "market":
                    hit, px, liq = True, self._adj(bar["open"], long), TAKER
                elif et == "stop":
                    hit = bar["high"] >= e if long else bar["low"] <= e
                    px, liq = self._adj(max(e, bar["open"]) if long else min(e, bar["open"]), long), TAKER
                else:  # limit
                    hit = bar["low"] <= e if long else bar["high"] >= e
                    px, liq = (min(e, bar["open"]) if long else max(e, bar["open"])), MAKER
                if not hit:
                    continue
                out.append(self._fill(p, ts, "buy" if long else "sell_short", px, "entry", liq))
                p.update(status="open", entry_px=px, opened_at=ts.isoformat(), hw=bar["high"], lw=bar["low"])
                entry_bar = True

            # ---- exits
            close_side = "sell" if long else "buy_to_cover"
            exit_px, note, liq = None, None, TAKER
            if is_opt:
                us, ut = ex["underlying_stop"], ex["underlying_target"]
                bull = ex["kind"] == "call"
                if (bar["low"] <= us) if bull else (bar["high"] >= us):
                    exit_px, note = self._option_value(t, us, ts), "stop"
                elif not entry_bar and ((bar["high"] >= ut) if bull else (bar["low"] <= ut)):
                    exit_px, note = self._option_value(t, ut, ts), "target"
            else:
                s, g = p["stop"], p["target"]
                if (bar["low"] <= s) if long else (bar["high"] >= s):
                    raw = s if entry_bar else (min(s, bar["open"]) if long else max(s, bar["open"]))
                    exit_px, note = self._adj(raw, not long), ("trail" if p.get("trailed") else "stop")
                elif g is not None and not entry_bar and ((bar["high"] >= g) if long else (bar["low"] <= g)):
                    exit_px, note, liq = g, "target", MAKER
            if exit_px is None and ex.get("max_hold_min") and p["opened_at"]:
                if ts >= pd.Timestamp(p["opened_at"]) + pd.Timedelta(minutes=ex["max_hold_min"]):
                    exit_px = self._option_value(t, bar["close"], ts) if is_opt else self._adj(bar["close"], not long)
                    note = "time"
            if exit_px is None and ex.get("flatten_at") and ts.strftime("%H:%M") >= ex["flatten_at"]:
                exit_px = self._option_value(t, bar["close"], ts) if is_opt else self._adj(bar["close"], not long)
                note = "close"
            if exit_px is not None:
                out.append(self._fill(p, ts, close_side if not is_opt else "sell", exit_px, note, liq))
                del self.pos[pid]
                cd = ex.get("cooldown_min", 0)
                if cd:
                    self.cooldown[symbol] = (ts + pd.Timedelta(minutes=cd)).isoformat()
                continue

            # ---- trailing stop, updated after the bar (never loosens)
            p["hw"], p["lw"] = max(p["hw"], bar["high"]), min(p["lw"], bar["low"])
            trail, atr = ex.get("trail_atr"), ex.get("atr")
            arm = ex.get("trail_after_r", 1.0)
            if trail and atr and not is_opt:
                risk = abs(p["entry_px"] - t["stop_price"])
                if long and p["hw"] - p["entry_px"] >= arm * risk:
                    new = p["hw"] - trail * atr
                    if new > p["stop"]:
                        p["stop"], p["trailed"] = new, True
                if not long and p["entry_px"] - p["lw"] >= arm * risk:
                    new = p["lw"] + trail * atr
                    if new < p["stop"]:
                        p["stop"], p["trailed"] = new, True

        if out:
            self.journal.add_fills(out)
        if self.autosave:
            self.save()
        return out

    def in_cooldown(self, symbol: str, ts) -> bool:
        until = self.cooldown.get(symbol)
        return bool(until) and pd.Timestamp(ts) < pd.Timestamp(until)
