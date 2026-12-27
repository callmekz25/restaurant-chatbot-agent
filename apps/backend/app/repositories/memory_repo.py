"""SQLite repository for cross-conversation long-term user memories (`user_memories`).

Scoped per `owner_id` (browser cookie `rb_owner_id`), upserts on `(owner_id, key)` instead of
appending duplicate rows, records `source` and ISO timestamps, and blocks credentials in code.
"""
from __future__ import annotations

import re
from typing import Any

from app.repositories.db import connect, now_iso
from mcp_server.schemas import MEMORY_KEYS

ALLOWED_MEMORY_KEYS: frozenset[str] = frozenset(MEMORY_KEYS)

_CREDENTIAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{6,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{10,}\b"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-+/=]{6,}"),
    re.compile(
        r"(?i)\b(?:api[_-]?key|llm_api_key|gemini_api_key|password|passwd|secret|"
        r"access_token|refresh_token|authorization|set-cookie|rb_owner_id)\b"
    ),
    re.compile(r"(?i)\b(?:token|cookie|credential)\s*[=:]"),
    re.compile(r"(?i)\brb_owner_id=[0-9a-f]{16,}\b"),
)


def contains_credential(key: str, value: str) -> bool:
    """Return True if `key` or `value` looks like a secret, token, cookie, or password."""
    combined = f"{key} {value}"
    return any(pattern.search(combined) for pattern in _CREDENTIAL_PATTERNS)


def upsert_user_memory(
    owner_id: str,
    key: str,
    value: str,
    source: str = "chat",
) -> dict[str, Any]:
    """Insert or update a single memory entry scoped by `owner_id` and `key`."""
    clean_owner = owner_id.strip()
    clean_key = key.strip().lower()
    clean_value = value.strip()[:300]
    clean_source = (source or "chat").strip()[:100] or "chat"

    if not clean_owner:
        raise ValueError("INVALID_OWNER: Thiếu owner_id.")
    if clean_key not in ALLOWED_MEMORY_KEYS:
        raise ValueError(
            f"INVALID_MEMORY_KEY: Khóa '{clean_key}' không nằm trong danh sách cho phép ({', '.join(MEMORY_KEYS)})."
        )
    if not clean_value:
        raise ValueError("INVALID_MEMORY_VALUE: Giá trị bộ nhớ không được rỗng.")
    if contains_credential(clean_key, clean_value):
        raise ValueError("CREDENTIAL_FORBIDDEN: Không được lưu thông tin xác thực, token, cookie hoặc mật khẩu.")

    ts = now_iso()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO user_memories (owner_id, key, value, source, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(owner_id, key) DO UPDATE SET
                value = excluded.value,
                source = excluded.source,
                updated_at = excluded.updated_at
            """,
            (clean_owner, clean_key, clean_value, clean_source, ts, ts),
        )
        conn.commit()
        row = conn.execute(
            "SELECT owner_id, key, value, source, created_at, updated_at FROM user_memories WHERE owner_id = ? AND key = ?",
            (clean_owner, clean_key),
        ).fetchone()
    return dict(row) if row is not None else {}


def get_user_memories(owner_id: str, keys: list[str] | None = None) -> list[dict[str, Any]]:
    """Read memory entries for `owner_id` only (optionally filtered by `keys`)."""
    clean_owner = owner_id.strip()
    if not clean_owner:
        return []
    with connect() as conn:
        if keys:
            clean_keys = [k.strip().lower() for k in keys if k and k.strip().lower() in ALLOWED_MEMORY_KEYS]
            if not clean_keys:
                return []
            placeholders = ",".join("?" for _ in clean_keys)
            rows = conn.execute(
                f"""
                SELECT key, value, source, created_at, updated_at
                FROM user_memories
                WHERE owner_id = ? AND key IN ({placeholders})
                ORDER BY updated_at DESC
                """,
                (clean_owner, *clean_keys),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT key, value, source, created_at, updated_at
                FROM user_memories
                WHERE owner_id = ?
                ORDER BY updated_at DESC
                """,
                (clean_owner,),
            ).fetchall()
    return [dict(r) for r in rows]
