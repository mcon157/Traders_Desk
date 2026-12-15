"""Bridge to Robinhood's official Trading MCP (https://agent.robinhood.com/mcp/trading).

This module does NOT talk to Robinhood. MCP tools are called by an MCP client (Claude Code,
Claude Desktop, ...) that you have connected to your Robinhood *Agentic* account. The desk's
job is to hand that client a fully specified, already-approved order intent, and to record
what came back.

Flow (see docs/research/03-robinhood-mcp-integration.md and CLAUDE.md):
  1. desk approve           -> you type the confirmation phrase for a LIVE ticket
  2. export_to_queue()      -> journal/live_queue/<ticket>.json (status "queued")
  3. MCP client             -> review_equity_order, shows you Robinhood's preview,
                               asks you in chat, then place_equity_order (one order per yes)
  4. desk record-fill       -> the fill is journaled against the ticket
"""

from __future__ import annotations

import json
from datetime import datetime

from ..journal import Journal
from ..models import Fill, OrderTicket


def order_intent(t: OrderTicket) -> dict:
    """Broker-neutral description of the entry order and its exit plan."""
    return {
        "ticket_id": t.id,
        "symbol": t.symbol,
        "side": "buy" if t.is_long else "sell_short",
        "quantity": t.qty,
        "order_type": t.entry_type,
        "price": t.entry_price,
        "time_in_force": t.time_in_force,
        "exit_plan": {
            "stop_price": t.stop_price,
            "target_price": t.target_price,
            "flatten_by": "15:55 ET (day trade)",
        },
        "max_loss_if_stopped": round(t.risk_dollars, 2),
        "setup": t.decision.setup,
        "thesis": t.decision.thesis,
    }


def export_to_queue(t: OrderTicket, journal: Journal) -> str:
    if t.mode != "live" or t.status != "approved":
        raise ValueError("only approved LIVE tickets can be queued for the MCP client")
    approvals = [e for e in journal.events("approval") if e["ticket"] == t.id and e["approved"]]
    if not any(e["by"] == "human" for e in approvals):
        raise ValueError("no human approval on record for this ticket")
    path = journal.queue_dir / f"{t.id}.json"
    payload = {
        "queued_at": datetime.now().isoformat(timespec="seconds"),
        "instructions": (
            "Call review_equity_order with this intent, show the user Robinhood's preview and warnings, "
            "and place_equity_order only after the user confirms this specific order in chat. "
            "Do not change symbol, side, quantity or price. Then run: "
            f"desk record-fill --ticket {t.id} --price <avg fill> --qty <filled qty>"
        ),
        "intent": order_intent(t),
    }
    path.write_text(json.dumps(payload, indent=2))
    t.status = "queued"
    journal.save_ticket(t)
    journal.log_event("queued_for_mcp", ticket=t.id, path=str(path))
    return str(path)


def record_fill(journal: Journal, ticket_id: str, price: float, qty: float, side: str = "",
                time: str = "", note: str = "entry") -> Fill:
    """Journal a live fill reported back by the MCP client (or typed by you)."""
    t = journal.load_ticket(ticket_id)
    if not side:
        side = ("buy" if t.is_long else "sell_short") if note == "entry" else ("sell" if t.is_long else "buy_to_cover")
    f = Fill(symbol=t.symbol, side=side, qty=qty, price=price,
             time=time or datetime.now().isoformat(timespec="seconds"),
             source=t.source, broker="robinhood", ticket_id=t.id, note=note)
    journal.add_fills([f])
    if note == "entry":
        t.status = "filled"
        journal.save_ticket(t)
        q = journal.queue_dir / f"{t.id}.json"
        if q.exists():
            q.rename(q.with_suffix(".done.json"))
    journal.log_event("live_fill", ticket=t.id, side=side, qty=qty, price=price, note=note)
    return f
