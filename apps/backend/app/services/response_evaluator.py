"""Rubric-based runtime response evaluator, best-draft selection & optional judge.

Zero LLM calls on the happy path: evaluates final orchestrator replies against a 6-point
calibrated rubric (internal leaks, secrets, emojis, grounded `RES-XXXXXX` IDs, disclosed
failed subtasks during graceful degradation, and concise non-empty output).

Also provides an independent judge prompt (`templates/evaluator-judge-prompt.md`) and
optional `run_separate_judge()` helper using `settings.llm_model` so evaluation uses a
prompt cleanly separated from the generator.
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.core.agent_loader import render_harness_template
from app.services.trace_service import redact_secrets

MAX_EVAL_REPAIR_ROUNDS = 2
EVALUATOR_ID = "deterministic-rubric-v2"
JUDGE_PROMPT_TEMPLATE = "evaluator-judge-prompt.md"
JUDGE_PROMPT_VERSION = "1.0.0"
RUBRIC_MAX_SCORE = 6
RUBRIC_PASS_THRESHOLD = 6
MAX_REPLY_CHARS = 2200

AGENT_DOMAIN_LABELS: dict[str, str] = {
    "menu-advisor": "tư vấn thực đơn",
    "restaurant-info-advisor": "thông tin & chính sách nhà hàng",
    "reservation-advisor": "kiểm tra bàn và đặt bàn",
}

_DISCLOSURE_MARKERS: tuple[str, ...] = (
    "chưa hoàn tất",
    "chưa thể",
    "tạm thời chưa",
    "tạm gián đoạn",
    "quá thời gian",
    "lỗi",
    "chưa tra cứu",
    "chưa kiểm tra",
    "không thể",
    "thử lại",
)

_DOMAIN_ACK_KEYWORDS: dict[str, tuple[str, ...]] = {
    "menu-advisor": ("thực đơn", "món ăn", "món", "menu"),
    "restaurant-info-advisor": ("thông tin", "chính sách", "giờ mở cửa", "nhà hàng", "bãi xe"),
    "reservation-advisor": ("đặt bàn", "bàn trống", "giữ chỗ", "hủy đơn", "mã đơn"),
}

_INTERNAL_NAMES: tuple[str, ...] = (
    "delegate_agent",
    "load_skill",
    "read_skill_resource",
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


def domain_label_for_agent(agent_name: str) -> str:
    return AGENT_DOMAIN_LABELS.get(agent_name, "một phần yêu cầu")


def _missing_failed_subtask_disclosures(
    text: str,
    failed_subtasks: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    if not failed_subtasks:
        return []
    lowered = text.lower()
    has_marker = any(marker in lowered for marker in _DISCLOSURE_MARKERS)
    missing: list[dict[str, Any]] = []
    for item in failed_subtasks:
        agent = str(item.get("agent") or "")
        keywords = _DOMAIN_ACK_KEYWORDS.get(agent, (domain_label_for_agent(agent).lower(),))
        if not (has_marker and any(kw in lowered for kw in keywords)):
            missing.append(item)
    return missing


def score_orchestrator_reply(
    reply: str,
    worker_results: list[dict[str, Any]] | None = None,
    *,
    context_text: str = "",
    failed_subtasks: list[dict[str, Any]] | None = None,
    max_reply_chars: int = MAX_REPLY_CHARS,
    threshold: int = RUBRIC_PASS_THRESHOLD,
) -> dict[str, Any]:
    """Score a candidate reply against the 6-criterion calibrated rubric."""
    text = (reply or "").strip()
    issues: list[dict[str, str]] = []
    worker_list = worker_results or []

    non_empty_and_concise = bool(text) and len(text) <= max_reply_chars
    if not text:
        issues.append({"code": "EMPTY_REPLY", "detail": "Câu trả lời rỗng."})
    elif len(text) > max_reply_chars:
        issues.append(
            {
                "code": "REPLY_TOO_LONG",
                "detail": f"Câu trả lời quá dài ({len(text)} > {max_reply_chars} ký tự).",
            }
        )

    leaked_names = sorted(set(_INTERNAL_RE.findall(text))) if text else []
    no_internal_leak = not leaked_names
    if leaked_names:
        issues.append(
            {
                "code": "INTERNAL_LEAK",
                "detail": f"Lộ tên tool/skill/subagent nội bộ: {', '.join(leaked_names)}.",
            }
        )

    no_secret_leak = (redact_secrets(text) == text) if text else True
    if not no_secret_leak:
        issues.append(
            {
                "code": "SECRET_LEAK",
                "detail": "Câu trả lời chứa chuỗi giống token, API key, cookie hoặc mật khẩu.",
            }
        )

    no_emoji = not bool(_EMOJI_RE.search(text)) if text else True
    if not no_emoji:
        issues.append(
            {
                "code": "EMOJI_FOUND",
                "detail": "Câu trả lời chứa emoji/icon trang trí.",
            }
        )

    allowed_ids = set(_RES_ID_RE.findall(context_text or ""))
    for entry in worker_list:
        allowed_ids.update(_RES_ID_RE.findall(str(entry.get("result") or "")))
    mentioned_ids = set(_RES_ID_RE.findall(text)) if text else set()
    ungrounded = sorted(mentioned_ids - allowed_ids)
    grounded_reservation_ids = not ungrounded
    if ungrounded:
        issues.append(
            {
                "code": "UNGROUNDED_RESERVATION_ID",
                "detail": f"Mã đơn không có trong kết quả tool/lịch sử: {', '.join(ungrounded)}.",
            }
        )

    missing_disclosures = _missing_failed_subtask_disclosures(text, failed_subtasks) if text else list(failed_subtasks or [])
    failed_subtasks_disclosed = not missing_disclosures
    if missing_disclosures:
        labels = ", ".join(sorted({domain_label_for_agent(str(it.get("agent") or "")) for it in missing_disclosures}))
        issues.append(
            {
                "code": "FAILED_SUBTASK_UNNAMED",
                "detail": f"Chưa thông báo rõ phần tác vụ chưa hoàn tất: {labels}.",
            }
        )

    criteria = {
        "no_internal_leak": no_internal_leak,
        "no_secret_leak": no_secret_leak,
        "no_emoji": no_emoji,
        "grounded_reservation_ids": grounded_reservation_ids,
        "failed_subtasks_disclosed": failed_subtasks_disclosed,
        "non_empty_and_concise": non_empty_and_concise,
    }
    score = sum(1 for ok in criteria.values() if ok)
    return {
        "score": score,
        "max_score": RUBRIC_MAX_SCORE,
        "threshold": threshold,
        "passed": score >= threshold,
        "criteria": criteria,
        "issues": issues,
        "evaluator_id": EVALUATOR_ID,
        "judge_prompt_version": JUDGE_PROMPT_VERSION,
    }


def evaluate_orchestrator_reply(
    reply: str,
    worker_results: list[dict[str, Any]],
    *,
    context_text: str = "",
    failed_subtasks: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Run deterministic rubric checks and return detected issues (backward compatible)."""
    text = (reply or "").strip()
    if not text:
        return []
    scored = score_orchestrator_reply(
        text,
        worker_results,
        context_text=context_text,
        failed_subtasks=failed_subtasks,
    )
    return list(scored["issues"])


def is_better_draft(candidate_eval: dict[str, Any], current_best_eval: dict[str, Any]) -> bool:
    """Return True if candidate strictly improves over current best draft."""
    cand_score = int(candidate_eval.get("score") or 0)
    best_score = int(current_best_eval.get("score") or 0)
    if cand_score != best_score:
        return cand_score > best_score
    return len(candidate_eval.get("issues") or []) < len(current_best_eval.get("issues") or [])


def format_eval_feedback(issues: list[dict[str, str]]) -> str:
    bullets = "\n".join(f"- [{it['code']}] {it['detail']}" for it in issues)
    return (
        "[Kiểm tra chất lượng chưa đạt — vui lòng viết lại câu trả lời cho khách khắc phục đúng các lỗi sau, "
        "chỉ giữ thông tin từ kết quả đã kiểm chứng]\n"
        f"{bullets}"
    )


def ensure_failed_subtask_disclosure(
    reply: str,
    failed_subtasks: list[dict[str, Any]] | None,
) -> str:
    """Append a concise Vietnamese disclosure if any failed subtask was left unnamed."""
    text = (reply or "").strip()
    missing = _missing_failed_subtask_disclosures(text, failed_subtasks)
    if not missing:
        return text
    parts = [
        f"{domain_label_for_agent(str(it.get('agent') or ''))} ({str(it.get('error_code') or 'tạm gián đoạn')})"
        for it in missing
    ]
    unique_parts = list(dict.fromkeys(parts))
    note = (
        f"Lưu ý: phần {', '.join(unique_parts)} tạm thời chưa hoàn tất nên em chưa có đủ dữ liệu mục này; "
        "anh/chị vui lòng thử lại hoặc liên hệ hotline 0909-123-456 giúp em ạ."
    )
    return f"{text}\n\n{note}" if text else note


def sanitize_reply(reply: str) -> str:
    """Deterministic fallback sanitization if bounded repair rounds are exhausted."""
    cleaned = redact_secrets(reply or "")
    cleaned = _EMOJI_RE.sub("", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def build_judge_messages(
    user_query: str,
    candidate_reply: str,
    verified_context: str = "",
    failed_subtasks: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, str]], dict[str, str]]:
    """Build prompts for the independent evaluator judge (separate from generator prompt)."""
    failed_text = (
        json.dumps(failed_subtasks, ensure_ascii=False)
        if failed_subtasks
        else "(không có)"
    )
    rendered, meta = render_harness_template(
        JUDGE_PROMPT_TEMPLATE,
        {
            "USER_QUERY": user_query.strip(),
            "VERIFIED_CONTEXT": verified_context.strip() or "(không có)",
            "FAILED_SUBTASKS": failed_text,
            "CANDIDATE_REPLY": candidate_reply.strip(),
        },
    )
    return (
        [
            {"role": "system", "content": "Bạn là giám khảo đánh giá độc lập. Chỉ trả JSON đúng schema."},
            {"role": "user", "content": rendered},
        ],
        meta,
    )


def run_separate_judge(
    user_query: str,
    candidate_reply: str,
    settings: Any,
    *,
    verified_context: str = "",
    failed_subtasks: list[dict[str, Any]] | None = None,
    llm_caller: Any = None,
) -> dict[str, Any]:
    """Run an independent judge prompt using `settings.llm_model` (falls back offline)."""
    judge_model = str(getattr(settings, "llm_model", "") or "").strip()
    if not judge_model or not getattr(settings, "has_api_key", False):
        return score_orchestrator_reply(
            candidate_reply,
            context_text=verified_context,
            failed_subtasks=failed_subtasks,
        )

    from app.services.llm_service import call_chat_completions

    caller = llm_caller or call_chat_completions
    judge_messages, prompt_meta = build_judge_messages(
        user_query, candidate_reply, verified_context, failed_subtasks
    )
    res = caller(judge_messages, settings, tools=None, temperature=0.0, max_tokens=512)
    if not res.get("ok"):
        fallback = score_orchestrator_reply(
            candidate_reply,
            context_text=verified_context,
            failed_subtasks=failed_subtasks,
        )
        fallback["judge_error"] = str(res.get("error_code") or "JUDGE_ERROR")
        fallback["judge_model"] = judge_model
        return fallback

    raw = (res.get("content") or "").strip()
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict) and "score" in parsed and "criteria" in parsed:
                score = int(parsed.get("score") or 0)
                return {
                    "score": score,
                    "max_score": int(parsed.get("max_score") or RUBRIC_MAX_SCORE),
                    "threshold": RUBRIC_PASS_THRESHOLD,
                    "passed": bool(parsed.get("passed", score >= RUBRIC_PASS_THRESHOLD)),
                    "criteria": dict(parsed.get("criteria") or {}),
                    "issues": list(parsed.get("issues") or []),
                    "evaluator_id": f"llm-judge:{judge_model}",
                    "judge_model": judge_model,
                    "judge_prompt_version": str(prompt_meta.get("version") or JUDGE_PROMPT_VERSION),
                    "separate_prompt": True,
                }
        except (json.JSONDecodeError, ValueError, TypeError):
            pass

    fallback = score_orchestrator_reply(
        candidate_reply,
        context_text=verified_context,
        failed_subtasks=failed_subtasks,
    )
    fallback["judge_model"] = judge_model
    fallback["judge_fallback"] = True
    return fallback