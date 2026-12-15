"""Operator (concierge team) login.

One shared password from OPERATOR_PASSWORD. Logging in returns a signed
token the dashboard sends as the X-Operator-Token header. Family pages use
their own private link instead and never see operator endpoints.

This is deliberately simple for a one-person concierge pilot. Before more
people join the team, replace it with real accounts.
"""

import hashlib
import hmac
import logging
import os
import time
from typing import Optional

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

log = logging.getLogger(__name__)

TOKEN_TTL = 60 * 60 * 24 * 14  # two weeks

# Paths that need an operator token. Everything else is public or uses a family link.
PROTECTED_PREFIXES = ("/api/cases", "/api/contacts", "/api/messages", "/api/accounts", "/api/ops")


def _password() -> str:
    pw = os.getenv("OPERATOR_PASSWORD")
    if not pw:
        log.warning("OPERATOR_PASSWORD is not set; using the development password 'changeme'.")
        return "changeme"
    return pw


def _secret() -> bytes:
    return (os.getenv("SECRET_KEY") or ("sigrun:" + _password())).encode()


def issue_token() -> str:
    expires = str(int(time.time()) + TOKEN_TTL)
    sig = hmac.new(_secret(), expires.encode(), hashlib.sha256).hexdigest()
    return f"{expires}.{sig}"


def check_token(token: Optional[str]) -> bool:
    if not token or "." not in token:
        return False
    expires, sig = token.split(".", 1)
    good = hmac.new(_secret(), expires.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, good) and expires.isdigit() and int(expires) > time.time()


def check_password(password: str) -> bool:
    return hmac.compare_digest(password.encode(), _password().encode())


class OperatorAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method != "OPTIONS" and request.url.path.startswith(PROTECTED_PREFIXES):
            if not check_token(request.headers.get("x-operator-token")):
                return JSONResponse({"detail": "Please sign in to the Sigrun team dashboard."}, status_code=401)
        return await call_next(request)
