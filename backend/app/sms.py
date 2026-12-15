"""Sending SMS.

SMS_MODE=dry_run (default): nothing leaves the server; messages are marked
sent and logged. Use this until you've registered a number with Twilio
(in the US that means A2P 10DLC registration; Canadian long codes have their
own carrier rules).

SMS_MODE=twilio: needs TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and
TWILIO_FROM_NUMBER (or TWILIO_MESSAGING_SERVICE_SID).
"""

from typing import Optional
import logging
import os
import re
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class SendResult:
    ok: bool
    provider_id: Optional[str] = None
    error: Optional[str] = None


def normalize_phone(raw: Optional[str], default_country: str = "1") -> Optional[str]:
    """Best-effort E.164. Handles North American numbers; leaves +-prefixed numbers alone."""
    if not raw:
        return None
    raw = raw.strip()
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("+") and 8 <= len(digits) <= 15:
        return "+" + digits
    if len(digits) == 10:
        return f"+{default_country}{digits}"
    if len(digits) == 11 and digits.startswith(default_country):
        return "+" + digits
    return None


def mode() -> str:
    return os.getenv("SMS_MODE", "dry_run")


def send_sms(to: str, body: str) -> SendResult:
    if mode() != "twilio":
        log.info("[dry run] SMS to %s: %s", to, body)
        return SendResult(ok=True, provider_id="dry-run")

    try:
        from twilio.rest import Client

        client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
        kwargs = {"to": to, "body": body}
        if os.getenv("TWILIO_MESSAGING_SERVICE_SID"):
            kwargs["messaging_service_sid"] = os.environ["TWILIO_MESSAGING_SERVICE_SID"]
        else:
            kwargs["from_"] = os.environ["TWILIO_FROM_NUMBER"]
        msg = client.messages.create(**kwargs)
        return SendResult(ok=True, provider_id=msg.sid)
    except Exception as e:
        log.exception("Twilio send failed")
        return SendResult(ok=False, error=str(e)[:300])
