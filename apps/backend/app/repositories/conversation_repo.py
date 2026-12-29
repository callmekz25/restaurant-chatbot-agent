"""SQLite repository for conversations, messages, summaries, and execution traces."""
from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from app.repositories.db import connect, now_iso


def create_conversation(title: str = "Cuộc trò chuyện mới", owner_id: str | None = None) -> dict[str, Any]:
    conv_id = f"conv_{uuid.uuid4().hex[:10]}"
    now = now_iso()
    with connect() as conn:
        conn.execute(
            "INSERT INTO conversations (id, owner_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (conv_id, owner_id, title[:80], now, now),
        )
        conn.commit()
    return {"id": conv_id, "title": title[:80], "created_at": now, "updated_at": now}


def list_conversations(limit: int = 30, owner_id: str | None = None) -> list[dict[str, Any]]:
    with connect() as conn:
        if owner_id is None:
            rows = conn.execute(
                "SELECT id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, title, created_at, updated_at FROM conversations WHERE owner_id = ? ORDER BY updated_at DESC LIMIT ?",
                (owner_id, limit),
            ).fetchall()
    return [dict(r) for r in rows]


def conversation_exists(conv_id: str, owner_id: str | None = None) -> bool:
    with connect() as conn:
        if owner_id is None:
            row = conn.execute("SELECT 1 FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        else:
            row = conn.execute(
                "SELECT 1 FROM conversations WHERE id = ? AND owner_id = ?",
                (conv_id, owner_id),
            ).fetchone()
    return row is not None


def get_conversation_owner(conv_id: str) -> str | None:
    """Return the cookie `owner_id` owning `conv_id`, or `None` if unset/missing."""
    with connect() as conn:
        row = conn.execute("SELECT owner_id FROM conversations WHERE id = ?", (conv_id,)).fetchone()
    if row is None:
        return None
    owner = row["owner_id"]
    return str(owner).strip() if owner else None


def update_conversation_title(conv_id: str, title: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE conversations SET title = ? WHERE id = ?", (title[:60], conv_id))
        conn.commit()


def _extract_cost_from_steps(steps: list[dict[str, Any]]) -> dict[str, Any] | None:
    for s in steps:
        if isinstance(s, dict) and s.get("type") == "agent" and not s.get("parent_id"):
            out = s.get("output")
            if isinstance(out, dict) and isinstance(out.get("cost"), dict):
                return out["cost"]
    return None


def _trace_from_row(row: sqlite3.Row) -> dict[str, Any]:
    usage = (
        {
            "prompt_tokens": int(row["prompt_tokens"] or 0),
            "completion_tokens": int(row["completion_tokens"] or 0),
            "total_tokens": int(row["total_tokens"] or 0),
        }
        if (row["total_tokens"] or 0) > 0
        else None
    )
    steps = json.loads(row["steps_json"] or "[]")
    result: dict[str, Any] = {
        "trace_id": row["trace_id"],
        "stop_reason": row["stop_reason"],
        "model": row["model"],
        "total_duration_ms": float(row["total_duration_ms"] or 0),
        "total_tokens": int(row["total_tokens"]) if (row["total_tokens"] or 0) > 0 else None,
        "usage": usage,
        "step_count": int(row["step_count"] or 0),
        "error_code": row["error_code"],
        "steps": steps,
    }
    cost = _extract_cost_from_steps(steps)
    if cost is not None:
        result["cost"] = cost
    return result


def append_message(
    conv_id: str,
    role: str,
    content: str,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    msg_id = f"msg_{uuid.uuid4().hex[:10]}"
    now = now_iso()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO messages (id, conversation_id, role, content, trace_json, created_at)
            VALUES (?, ?, ?, ?, NULL, ?)
            """,
            (msg_id, conv_id, role, content, now),
        )
        if trace is not None:
            trace_id = str(trace.get("trace_id") or f"tr_{uuid.uuid4().hex[:10]}")
            trace["trace_id"] = trace_id
            usage = trace.get("usage") or {}
            stop_reason = str(trace.get("stop_reason") or "")
            error_code = trace.get("error_code")
            if error_code is None and stop_reason and stop_reason != "NO_TOOL_CALL":
                error_code = stop_reason
            conn.execute(
                """
                INSERT INTO traces (
                    trace_id, conversation_id, message_id, stop_reason, model,
                    total_duration_ms, prompt_tokens, completion_tokens, total_tokens,
                    step_count, error_code, steps_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace_id,
                    conv_id,
                    msg_id,
                    stop_reason,
                    str(trace.get("model") or ""),
                    float(trace.get("total_duration_ms") or 0),
                    int(usage.get("prompt_tokens") or 0),
                    int(usage.get("completion_tokens") or 0),
                    int(usage.get("total_tokens") or trace.get("total_tokens") or 0),
                    int(trace.get("step_count") or len(trace.get("steps") or [])),
                    error_code,
                    json.dumps(trace.get("steps") or [], ensure_ascii=False),
                    now,
                ),
            )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
        conn.commit()
    return {
        "id": msg_id,
        "conversation_id": conv_id,
        "role": role,
        "content": content,
        "trace": trace,
        "created_at": now,
    }


def get_messages(conv_id: str, limit: int | None = None) -> list[dict[str, Any]]:
    base_select = """
        SELECT
            m.id, m.conversation_id, m.role, m.content, m.trace_json, m.created_at,
            t.trace_id, t.stop_reason, t.model, t.total_duration_ms,
            t.prompt_tokens, t.completion_tokens, t.total_tokens,
            t.step_count, t.error_code, t.steps_json
        FROM messages m
        LEFT JOIN traces t ON t.message_id = m.id
        WHERE m.conversation_id = ?
    """
    with connect() as conn:
        if limit is None:
            rows = conn.execute(
                f"{base_select} ORDER BY m.created_at ASC, m.rowid ASC",
                (conv_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT * FROM (
                    {base_select}
                    ORDER BY m.created_at DESC, m.rowid DESC
                    LIMIT ?
                )
                ORDER BY created_at ASC
                """,
                (conv_id, int(limit)),
            ).fetchall()
    result: list[dict[str, Any]] = []
    for r in rows:
        legacy_raw = r["trace_json"]
        if r["trace_id"] is not None:
            trace_obj = _trace_from_row(r)
        elif legacy_raw:
            trace_obj = json.loads(legacy_raw)
        else:
            trace_obj = None
        result.append(
            {
                "id": r["id"],
                "conversation_id": r["conversation_id"],
                "role": r["role"],
                "content": r["content"],
                "trace": trace_obj,
                "created_at": r["created_at"],
            }
        )
    return result


def get_conversation_trace(conv_id: str) -> dict[str, Any]:
    """Aggregate all execution trace steps belonging to a conversation in chronological order."""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT
                trace_id, stop_reason, model, total_duration_ms,
                prompt_tokens, completion_tokens, total_tokens,
                step_count, error_code, steps_json
            FROM traces
            WHERE conversation_id = ?
            ORDER BY created_at ASC, rowid ASC
            """,
            (conv_id,),
        ).fetchall()

    steps: list[dict[str, Any]] = []
    total_duration_ms = 0.0
    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0
    total_cost_usd = 0.0
    cost_found = False
    last_price_in: float | None = None
    last_price_out: float | None = None
    last_stop_reason = ""
    last_model = ""
    last_error_code: str | None = None

    for turn_idx, r in enumerate(rows, start=1):
        prefix = f"t{turn_idx}"
        trace_id = str(r["trace_id"])
        raw_steps = json.loads(r["steps_json"] or "[]")
        turn_cost = _extract_cost_from_steps(raw_steps)
        if turn_cost is not None:
            cost_found = True
            total_cost_usd += float(turn_cost.get("estimated_cost_usd") or 0.0)
            if turn_cost.get("price_per_1m_input_usd") is not None:
                last_price_in = float(turn_cost["price_per_1m_input_usd"])
            if turn_cost.get("price_per_1m_output_usd") is not None:
                last_price_out = float(turn_cost["price_per_1m_output_usd"])
        for s in raw_steps:
            if not isinstance(s, dict):
                continue
            orig_id = str(s.get("step_id") or "")
            orig_parent = s.get("parent_id")
            steps.append(
                {
                    **s,
                    "step_id": f"{prefix}:{orig_id}" if orig_id else f"{prefix}:step_{len(steps) + 1}",
                    "parent_id": f"{prefix}:{orig_parent}" if orig_parent else None,
                    "turn": turn_idx,
                    "trace_id": trace_id,
                }
            )
        total_duration_ms += float(r["total_duration_ms"] or 0)
        prompt_tokens += int(r["prompt_tokens"] or 0)
        completion_tokens += int(r["completion_tokens"] or 0)
        total_tokens += int(r["total_tokens"] or 0)
        last_stop_reason = str(r["stop_reason"] or last_stop_reason)
        last_model = str(r["model"] or last_model)
        if r["error_code"]:
            last_error_code = str(r["error_code"])

    usage = (
        {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
        }
        if total_tokens > 0
        else None
    )
    result: dict[str, Any] = {
        "trace_id": conv_id,
        "conversation_id": conv_id,
        "turn_count": len(rows),
        "stop_reason": last_stop_reason,
        "model": last_model,
        "total_duration_ms": round(total_duration_ms, 2),
        "total_tokens": total_tokens if total_tokens > 0 else None,
        "usage": usage,
        "step_count": len(steps),
        "error_code": last_error_code,
        "steps": steps,
    }
    if cost_found:
        cost_obj: dict[str, Any] = {"estimated_cost_usd": round(total_cost_usd, 6)}
        if last_price_in is not None:
            cost_obj["price_per_1m_input_usd"] = last_price_in
        if last_price_out is not None:
            cost_obj["price_per_1m_output_usd"] = last_price_out
        result["cost"] = cost_obj
    return result


def get_conversation_summary(conversation_id: str) -> tuple[str, int]:
    """Return `(summary_text, summarized_message_count)` for `conversation_id`."""
    with connect() as conn:
        row = conn.execute(
            "SELECT summary, summary_msg_count FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
    if row is None:
        return "", 0
    return str(row["summary"] or ""), int(row["summary_msg_count"] or 0)


def save_conversation_summary(conversation_id: str, summary: str, msg_count: int) -> None:
    """Persist compacted summary of the oldest `msg_count` messages."""
    with connect() as conn:
        conn.execute(
            "UPDATE conversations SET summary = ?, summary_msg_count = ?, updated_at = ? WHERE id = ?",
            (summary.strip(), max(0, int(msg_count)), now_iso(), conversation_id),
        )
        conn.commit()


def _plan_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "plan_id": row["plan_id"],
        "conversation_id": row["conversation_id"],
        "goal": row["goal"],
        "status": row["status"],
        "pause_reason": row["pause_reason"],
        "steps": json.loads(row["steps_json"] or "[]"),
        "artifacts": json.loads(row["artifacts_json"] or "{}"),
        "decisions": json.loads(row["decisions_json"] or "{}"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def upsert_agent_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Insert or update an execution plan checkpoint in `agent_plans`."""
    now = str(plan.get("updated_at") or now_iso())
    created_at = str(plan.get("created_at") or now)
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO agent_plans (
                plan_id, conversation_id, goal, status, pause_reason,
                steps_json, artifacts_json, decisions_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(plan_id) DO UPDATE SET
                goal = excluded.goal,
                status = excluded.status,
                pause_reason = excluded.pause_reason,
                steps_json = excluded.steps_json,
                artifacts_json = excluded.artifacts_json,
                decisions_json = excluded.decisions_json,
                updated_at = excluded.updated_at
            """,
            (
                str(plan["plan_id"]),
                str(plan["conversation_id"]),
                str(plan.get("goal") or ""),
                str(plan.get("status") or "running"),
                plan.get("pause_reason"),
                json.dumps(plan.get("steps") or [], ensure_ascii=False),
                json.dumps(plan.get("artifacts") or {}, ensure_ascii=False),
                json.dumps(plan.get("decisions") or {}, ensure_ascii=False),
                created_at,
                now,
            ),
        )
        conn.commit()
    return {**plan, "created_at": created_at, "updated_at": now}


def get_latest_agent_plan(conversation_id: str, *, status: str | None = None) -> dict[str, Any] | None:
    """Return the latest execution plan for `conversation_id` (optionally filtered by `status`)."""
    with connect() as conn:
        if status is None:
            row = conn.execute(
                """
                SELECT * FROM agent_plans
                WHERE conversation_id = ?
                ORDER BY updated_at DESC, rowid DESC
                LIMIT 1
                """,
                (conversation_id,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM agent_plans
                WHERE conversation_id = ? AND status = ?
                ORDER BY updated_at DESC, rowid DESC
                LIMIT 1
                """,
                (conversation_id, status),
            ).fetchone()
    return _plan_from_row(row) if row is not None else None


def get_agent_plan(plan_id: str) -> dict[str, Any] | None:
    """Return a single execution plan by `plan_id`."""
    with connect() as conn:
        row = conn.execute("SELECT * FROM agent_plans WHERE plan_id = ?", (plan_id,)).fetchone()
    return _plan_from_row(row) if row is not None else None


def list_agent_plans(conversation_id: str, limit: int = 20) -> list[dict[str, Any]]:
    """List execution plans for `conversation_id` (newest first)."""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM agent_plans
            WHERE conversation_id = ?
            ORDER BY updated_at DESC, rowid DESC
            LIMIT ?
            """,
            (conversation_id, int(limit)),
        ).fetchall()
    return [_plan_from_row(r) for r in rows]


def supersede_paused_plans(conversation_id: str) -> int:
    """Mark any paused plans for `conversation_id` as `superseded` when a new unrelated turn starts."""
    now = now_iso()
    with connect() as conn:
        cur = conn.execute(
            """
            UPDATE agent_plans
            SET status = 'superseded', pause_reason = COALESCE(pause_reason, 'SUPERSEDED_BY_NEW_TURN'), updated_at = ?
            WHERE conversation_id = ? AND status = 'paused'
            """,
            (now, conversation_id),
        )
        conn.commit()
        return cur.rowcount
