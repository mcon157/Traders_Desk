"""Optional second opinion: Claude reads a ticket and argues against it.

This agent never proposes or approves anything. Its critique is stored in decision.review and
shows up in the approval prompt and the reports. Needs `pip install -e ".[llm]"` and
ANTHROPIC_API_KEY in your environment.
"""

from __future__ import annotations

import json
import os

from ..models import OrderTicket

SYSTEM = (
    "You are the skeptical risk reviewer on a small day-trading desk. You get one proposed order with "
    "its rationale. In under 150 words: (1) the strongest reason this trade fails, (2) what in the given "
    "numbers supports or contradicts the thesis, (3) anything that should block it (missing stop, size, "
    "event risk). Be concrete; do not give generic disclaimers; do not invent data you were not given."
)


def review_ticket(t: OrderTicket, cfg: dict) -> str:
    rc = cfg.get("llm_reviewer", {})
    if not rc.get("enabled") or not os.environ.get("ANTHROPIC_API_KEY"):
        return ""
    try:
        import anthropic
    except ImportError:
        return ""
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=rc.get("model", "claude-sonnet-5-5"),
        max_tokens=int(rc.get("max_tokens", 800)),
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(t.to_dict(), indent=2, default=str)}],
    )
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
