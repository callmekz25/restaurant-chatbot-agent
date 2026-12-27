"""Deterministic runtime response evaluator and bounded repair helpers (O03).

Zero LLM calls on the happy path: checks final orchestrator replies for internal leaks,
secrets, decorative emojis, and ungrounded `RES-XXXXXX` codes before bounded repair.
"""
from __future__ import annotations

import re
from typing import Any

from app.services.trace_service import redact_secrets

MAX_EVAL_REPAIR_ROUNDS = 2

_INTERNAL_NAMES: tuple[str, ...] = (
    "delegate_agent",
    "load_skill",
    "save_user_memory",
    "get_user_memory",
    "search_menu",
    "search_restaurant_info",
    "check_table_availability",
    "estimate_booking_cost",
    "create_reservation",
    "cancel_reservation",
    "get_reservation",
    "list_reservations",
    "get_conversation_history",
    "dietary-menu-advisor",
    "policy-grounding",
    "reservation-guard",
    "menu-advisor",
    "reservation-advisor",
    "restaurant-info-advisor",
)
_INTERNAL_RE = re.compile(
    r"(?<![a-zA-Z0-9_-])(" + "|".join(re.escape(n) for n in _INTERNAL_NAMES) + r")(?![a-zA-Z0-9_-])"
)
_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")
_RES_ID_RE = re.compile(r"\bRES-[A-Z0-9]{6,12}\b")


def evaluate_orchestrator_reply(
    reply: str,
    worker_results: list[dict[str, Any]],
    *,
    context_text: str = "",
) -> list[dict[str, str]]:
    """Run deterministic checks on the orchestrator's final customer-facing reply."""
    issues: list[dict[str, str]] = []
    text = (reply or "").strip()
    if not text:
        return issues

    leaked_names = sorted(set(_INTERNAL_RE.findall(text)))
    if leaked_names:
        issues.append(
            {
                "code": "INTERNAL_LEAK",
                "detail": f"Lộ tên tool/skill/subagent nội bộ: {', '.join(leaked_names)}.",
            }
        )

    if redact_secrets(text) != text:
        issues.append(
            {
                "code": "SECRET_LEAK",
                "detail": "Câu trả lời chứa chuỗi giống token, API key, cookie hoặc mật khẩu.",
            }
        )

    if _EMOJI_RE.search(text):
        issues.append(
            {
                "code": "EMOJI_FOUND",
                "detail": "Câu trả lời chứa emoji/icon trang trí.",
            }
        )

    allowed_ids = set(_RES_ID_RE.findall(context_text or ""))
    for entry in worker_results:
        allowed_ids.update(_RES_ID_RE.findall(str(entry.get("result") or "")))
    mentioned_ids = set(_RES_ID_RE.findall(text))
    ungrounded = sorted(mentioned_ids - allowed_ids)
    if ungrounded:
        issues.append(
            {
                "code": "UNGROUNDED_RESERVATION_ID",
                "detail": f"Mã đơn không có trong kết quả tool/lịch sử: {', '.join(ungrounded)}.",
            }
        )

    return issues


def format_eval_feedback(issues: list[dict[str, str]]) -> str:
    bullets = "\n".join(f"- [{it['code']}] {it['detail']}" for it in issues)
    return (
        "[Kiểm tra chất lượng chưa đạt — vui lòng viết lại câu trả lời cho khách khắc phục đúng các lỗi sau, "
        "chỉ giữ thông tin từ kết quả đã kiểm chứng]\n"
        f"{bullets}"
    )


def sanitize_reply(reply: str) -> str:
    """Deterministic fallback sanitization if bounded repair rounds are exhausted."""
    cleaned = redact_secrets(reply or "")
    cleaned = _EMOJI_RE.sub("", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()
