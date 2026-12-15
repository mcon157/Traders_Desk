"""Human-in-the-loop approval.

Paper mode: agents may auto-approve (config paper.auto_approve), because no money moves.
Live mode:  every ticket needs you, at a real terminal, to type the exact confirmation
            phrase (e.g. "BUY 40 MP"). There is deliberately no flag, environment variable
            or config value that skips this, and the prompt refuses piped/scripted input.
"""

from __future__ import annotations

import sys

from .journal import Journal
from .models import OrderTicket


def confirmation_phrase(t: OrderTicket) -> str:
    return f"{t.side.upper()} {t.qty} {t.symbol}"


def phrase_matches(t: OrderTicket, typed: str) -> bool:
    return typed.strip().upper() == confirmation_phrase(t).upper()


def render_ticket(t: OrderTicket) -> str:
    d = t.decision
    rr = f"{t.reward_risk:.2f}" if t.reward_risk is not None else "hold to close"
    tgt = f"${t.target_price:,.2f}" if t.target_price is not None else "none"
    lines = [
        "=" * 72,
        f"[{t.mode.upper()}] {t.side.upper()} {t.qty} {t.symbol}   source: {t.source}   id: {t.id}",
        f"entry {t.entry_type} ${t.entry_price:,.2f}   stop ${t.stop_price:,.2f}   target {tgt}",
        f"risk ${t.risk_dollars:,.2f} ({t.risk_per_share:.2f}/sh)   notional ${t.notional:,.0f}   R:R {rr}",
        "-" * 72,
        f"setup: {d.setup}",
        f"thesis: {d.thesis}",
        f"invalidation: {d.invalidation}",
    ]
    if d.signals:
        sig = ", ".join(f"{k}={v}" for k, v in d.signals.items())
        lines.append(f"signals: {sig}")
    if d.risks:
        lines.append("risks: " + "; ".join(d.risks))
    if d.review:
        lines.append(f"review: {d.review}")
    lines.append("=" * 72)
    return "\n".join(lines)


def request_approval(t: OrderTicket, journal: Journal, cfg: dict) -> bool:
    """Ask for approval. Returns True if approved. Records the decision either way."""
    if t.mode == "paper" and cfg.get("paper", {}).get("auto_approve", False):
        t.status = "approved"
        journal.save_ticket(t)
        journal.log_event("approval", ticket=t.id, mode="paper", by="auto-paper", approved=True)
        return True

    print(render_ticket(t))
    if t.mode == "live":
        if not sys.stdin.isatty():
            raise RuntimeError(
                "Live approval needs an interactive terminal; approvals cannot be piped or scripted."
            )
        phrase = confirmation_phrase(t)
        typed = input(f'LIVE ORDER. Type "{phrase}" to approve (anything else declines): ')
        ok = phrase_matches(t, typed)
    else:
        typed = input("Approve this paper trade? [y/N]: ")
        ok = typed.strip().lower() in ("y", "yes")

    t.status = "approved" if ok else "declined"
    journal.save_ticket(t)
    journal.log_event("approval", ticket=t.id, mode=t.mode, by="human", approved=ok)
    print("approved" if ok else "declined")
    return ok
