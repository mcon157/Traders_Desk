"""The journal: tickets (one JSON each), fills (one CSV), and an append-only event log.

The journal lives in journal/ by default, which is git-ignored: it holds your real trades.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from .models import Fill, OrderTicket

FILL_FIELDS = [
    "fill_id", "ticket_id", "time", "symbol", "asset_type", "contract",
    "side", "qty", "price", "fees", "source", "broker", "note", "book",
]


class Journal:
    def __init__(self, root):
        self.root = Path(root)
        self.tickets_dir = self.root / "tickets"
        self.queue_dir = self.root / "live_queue"
        self.scans_dir = self.root / "scans"
        for d in (self.tickets_dir, self.queue_dir, self.scans_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.fills_path = self.root / "fills.csv"
        self.events_path = self.root / "events.jsonl"

    # ---- tickets -------------------------------------------------------
    def save_ticket(self, t: OrderTicket) -> None:
        (self.tickets_dir / f"{t.id}.json").write_text(json.dumps(t.to_dict(), indent=2))

    def load_ticket(self, ticket_id: str) -> OrderTicket:
        return OrderTicket.from_dict(json.loads((self.tickets_dir / f"{ticket_id}.json").read_text()))

    def tickets(self, status=None, source=None) -> list[OrderTicket]:
        out = []
        for p in sorted(self.tickets_dir.glob("*.json")):
            t = OrderTicket.from_dict(json.loads(p.read_text()))
            if status and t.status != status:
                continue
            if source and t.source != source:
                continue
            out.append(t)
        return sorted(out, key=lambda t: t.created_at)

    # ---- fills ---------------------------------------------------------
    def add_fills(self, fills: list[Fill]) -> int:
        """Append fills, skipping any fill_id already present. Returns number written."""
        existing = set(self.fills()["fill_id"]) if self.fills_path.exists() else set()
        new = [f for f in fills if f.fill_id not in existing]
        write_header = not self.fills_path.exists()
        with open(self.fills_path, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FILL_FIELDS)
            if write_header:
                w.writeheader()
            for f in new:
                d = f.to_dict()
                w.writerow({k: d.get(k, "") for k in FILL_FIELDS})
        return len(new)

    def fills(self) -> pd.DataFrame:
        if not self.fills_path.exists():
            return pd.DataFrame(columns=FILL_FIELDS)
        df = pd.read_csv(self.fills_path, dtype={"ticket_id": str, "contract": str, "note": str, "book": str})
        for col in ("ticket_id", "contract", "note", "book"):
            if col not in df:
                df[col] = ""
            df[col] = df[col].fillna("")
        df["time"] = pd.to_datetime(df["time"])
        return df

    # ---- audit trail ---------------------------------------------------
    def log_event(self, kind: str, **data) -> None:
        rec = {"at": datetime.now().isoformat(timespec="seconds"), "kind": kind, **data}
        with open(self.events_path, "a") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")

    def events(self, kind=None) -> list[dict]:
        if not self.events_path.exists():
            return []
        recs = [json.loads(line) for line in self.events_path.read_text().splitlines() if line.strip()]
        return [r for r in recs if kind is None or r["kind"] == kind]

    def save_scan(self, name: str, df: pd.DataFrame) -> Path:
        p = self.scans_dir / f"{name}.csv"
        df.to_csv(p, index=False)
        return p
