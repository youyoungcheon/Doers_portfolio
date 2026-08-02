"""Slack 어댑터. mock: out/report/slack_outbox.md 에 발송 내용 축적."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import OUT
from adapters import adapter_mode, fallback_warning


def send_dm(recipient, text):
    if adapter_mode() == "real":
        print(fallback_warning("slack"), file=sys.stderr)
    outbox = os.path.join(OUT, "report", "slack_outbox.md")
    os.makedirs(os.path.dirname(outbox), exist_ok=True)
    with open(outbox, "a", encoding="utf-8") as f:
        f.write(f"## DM → {recipient}\n{text}\n\n")
    return {"ok": True, "recipient": recipient, "mock": adapter_mode() != "real"}
