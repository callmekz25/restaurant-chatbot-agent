"""Anonymous browser-scoped session ID stored in an HttpOnly cookie (no login required)."""
from __future__ import annotations

import re
import uuid

from fastapi import Request, Response

OWNER_COOKIE_NAME = "rb_owner_id"
OWNER_COOKIE_MAX_AGE = 60 * 60 * 24 * 365  # 1 year
_OWNER_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def resolve_owner_id(request: Request) -> tuple[str, bool]:
    """Return `(owner_id, is_new)` from the request cookie, generating a UUID if missing/invalid."""
    raw = (request.cookies.get(OWNER_COOKIE_NAME) or "").strip()
    if _OWNER_ID_RE.match(raw):
        return raw, False
    return uuid.uuid4().hex, True


def attach_owner_cookie(request: Request, response: Response, owner_id: str) -> None:
    """Attach the anonymous owner cookie to the HTTP response."""
    response.set_cookie(
        key=OWNER_COOKIE_NAME,
        value=owner_id,
        max_age=OWNER_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=(request.url.scheme == "https"),
        path="/",
    )
