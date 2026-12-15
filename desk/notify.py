"""Push notifications to your phone through ntfy (https://ntfy.sh, free, no account needed).

Set notify.ntfy_topic in config/desk.yaml (or NTFY_TOPIC in .env) to a long random string and
subscribe to that topic in the ntfy app. Anyone who knows the topic name can read it, so never
put account numbers or credentials in a message. Failures never stop the desk.
"""

from __future__ import annotations

import logging
import os
import urllib.request

log = logging.getLogger("desk")


def send(cfg: dict, title: str, message: str, tags: str = "chart_with_upwards_trend", priority: str = "default") -> bool:
    n = cfg.get("notify", {}) or {}
    topic = n.get("ntfy_topic") or os.environ.get("NTFY_TOPIC", "")
    log.info("notify | %s | %s", title, message.replace("\n", " / "))
    if not topic:
        return False
    server = n.get("ntfy_server", "https://ntfy.sh").rstrip("/")
    req = urllib.request.Request(f"{server}/{topic}", data=message.encode(), method="POST",
                                 headers={"Title": title, "Tags": tags, "Priority": priority})
    try:
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except Exception as e:  # never let a notification failure stop trading logic
        log.warning("notify failed: %s", e)
        return False
