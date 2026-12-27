"""Execution plan & checkpoint persistence for multi-step agent turns (A02 Planning & State).

Primary storage is the SQLite `agent_plans` table (alongside `messages`, `reservations`,
and `traces`). The module also exposes `export_plan_snapshot()` to write human-readable
atomic JSON snapshots for audit logs and checkpoint inspection.
"""
from __future__ import annotations

import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from app.repositories.conversation_repo import (
    get_agent_plan,
    get_latest_agent_plan,
    list_agent_plans,
    supersede_paused_plans,
    upsert_agent_plan,
)
from app.repositories.db import now_iso

PlanStatus = Literal["running", "paused", "completed", "failed", "superseded"]
StepStatus = Literal["pending", "running", "done", "failed", "skipped"]

_DONE_WHEN_BY_AGENT: dict[str, str] = {
    "menu-advisor": "Trả về món ăn, giá tiền và thành phần/định lượng từ search_menu",
    "restaurant-info-advisor": "Trả về thông tin/chính sách khớp từ search_restaurant_info hoặc báo chưa đủ thông tin kèm hotline",
    "reservation-advisor": "Kiểm chứng bàn trống/chi phí/đơn từ tool; thao tác ghi chỉ thực thi khi khách đã xác nhận",
}


def default_done_when(agent_name: str) -> str:
    return _DONE_WHEN_BY_AGENT.get(agent_name, "Hoàn thành nhiệm vụ bằng dữ liệu tool thật và báo cáo ngắn gọn")


@dataclass
class PlanStep:
    step_id: str
    agent_name: str
    task: str
    done_when: str
    status: StepStatus = "pending"
    tool_call_id: str = ""
    result_summary: str | None = None
    error_code: str | None = None
    attempts: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "PlanStep":
        return cls(
            step_id=str(raw.get("step_id") or ""),
            agent_name=str(raw.get("agent_name") or ""),
            task=str(raw.get("task") or ""),
            done_when=str(raw.get("done_when") or default_done_when(str(raw.get("agent_name") or ""))),
            status=raw.get("status") or "pending",  # type: ignore[arg-type]
            tool_call_id=str(raw.get("tool_call_id") or ""),
            result_summary=raw.get("result_summary"),
            error_code=raw.get("error_code"),
            attempts=int(raw.get("attempts") or 0),
        )


@dataclass
class PlanState:
    plan_id: str
    conversation_id: str
    goal: str
    status: PlanStatus = "running"
    pause_reason: str | None = None
    steps: list[PlanStep] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    decisions: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    @classmethod
    def create(
        cls,
        conversation_id: str,
        goal: str,
        delegations: list[dict[str, str]],
        *,
        decisions: dict[str, Any] | None = None,
    ) -> "PlanState":
        steps = [
            PlanStep(
                step_id=f"s{idx}",
                agent_name=str(d.get("agent_name") or ""),
                task=str(d.get("task") or "").strip(),
                done_when=default_done_when(str(d.get("agent_name") or "")),
                tool_call_id=str(d.get("tool_call_id") or ""),
            )
            for idx, d in enumerate(delegations, start=1)
        ]
        now = now_iso()
        return cls(
            plan_id=f"plan_{uuid.uuid4().hex[:10]}",
            conversation_id=conversation_id,
            goal=goal,
            status="running",
            steps=steps,
            decisions=dict(decisions or {}),
            created_at=now,
            updated_at=now,
        )

    def append_delegations(self, delegations: list[dict[str, str]]) -> list[PlanStep]:
        start_idx = len(self.steps) + 1
        added: list[PlanStep] = []
        for offset, d in enumerate(delegations):
            agent_name = str(d.get("agent_name") or "")
            step = PlanStep(
                step_id=f"s{start_idx + offset}",
                agent_name=agent_name,
                task=str(d.get("task") or "").strip(),
                done_when=default_done_when(agent_name),
                tool_call_id=str(d.get("tool_call_id") or ""),
            )
            self.steps.append(step)
            added.append(step)
        self.updated_at = now_iso()
        return added

    def mark_step_running(self, step: PlanStep) -> None:
        step.status = "running"
        step.attempts += 1
        step.error_code = None
        self.status = "running"
        self.pause_reason = None
        self.updated_at = now_iso()

    def mark_step_done(self, step: PlanStep, summary: str, artifacts_snapshot: dict[str, Any] | None = None) -> None:
        step.status = "done"
        step.result_summary = summary
        step.error_code = None
        if artifacts_snapshot is not None:
            self.artifacts = artifacts_snapshot
        self.updated_at = now_iso()

    def mark_step_failed(
        self,
        step: PlanStep,
        error_code: str,
        summary: str | None = None,
        artifacts_snapshot: dict[str, Any] | None = None,
    ) -> None:
        step.status = "failed"
        step.error_code = error_code
        if summary is not None:
            step.result_summary = summary
        if artifacts_snapshot is not None:
            self.artifacts = artifacts_snapshot
        self.updated_at = now_iso()

    def pause(self, reason: str, artifacts_snapshot: dict[str, Any] | None = None) -> None:
        self.status = "paused"
        self.pause_reason = reason
        if artifacts_snapshot is not None:
            self.artifacts = artifacts_snapshot
        self.updated_at = now_iso()

    def complete(self, artifacts_snapshot: dict[str, Any] | None = None) -> None:
        self.status = "completed"
        self.pause_reason = None
        if artifacts_snapshot is not None:
            self.artifacts = artifacts_snapshot
        self.updated_at = now_iso()

    def completed_step_ids(self) -> list[str]:
        return [s.step_id for s in self.steps if s.status == "done"]

    def pending_steps(self) -> list[PlanStep]:
        return [s for s in self.steps if s.status != "done" and s.status != "skipped"]

    def next_step_index(self) -> int | None:
        for idx, s in enumerate(self.steps):
            if s.status not in ("done", "skipped"):
                return idx
        return None

    def progress_summary(self) -> dict[str, Any]:
        done_count = sum(1 for s in self.steps if s.status == "done")
        return {
            "plan_id": self.plan_id,
            "status": self.status,
            "pause_reason": self.pause_reason,
            "done": done_count,
            "total": len(self.steps),
            "next_step_id": self.steps[idx].step_id if (idx := self.next_step_index()) is not None else None,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "conversation_id": self.conversation_id,
            "goal": self.goal,
            "status": self.status,
            "pause_reason": self.pause_reason,
            "decisions": dict(self.decisions),
            "artifacts": dict(self.artifacts),
            "steps": [s.to_dict() for s in self.steps],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "PlanState":
        return cls(
            plan_id=str(raw["plan_id"]),
            conversation_id=str(raw["conversation_id"]),
            goal=str(raw.get("goal") or ""),
            status=raw.get("status") or "paused",  # type: ignore[arg-type]
            pause_reason=raw.get("pause_reason"),
            steps=[PlanStep.from_dict(s) for s in (raw.get("steps") or [])],
            artifacts=dict(raw.get("artifacts") or {}),
            decisions=dict(raw.get("decisions") or {}),
            created_at=str(raw.get("created_at") or now_iso()),
            updated_at=str(raw.get("updated_at") or now_iso()),
        )


def save_plan(plan: PlanState) -> PlanState:
    """Persist `plan` into SQLite `agent_plans`."""
    saved = upsert_agent_plan(plan.to_dict())
    plan.created_at = saved["created_at"]
    plan.updated_at = saved["updated_at"]
    return plan


def load_latest_plan(conversation_id: str, *, status: str | None = None) -> PlanState | None:
    row = get_latest_agent_plan(conversation_id, status=status)
    return PlanState.from_dict(row) if row is not None else None


def load_resumable_plan(conversation_id: str) -> PlanState | None:
    return load_latest_plan(conversation_id, status="paused")


def load_plan_by_id(plan_id: str) -> PlanState | None:
    row = get_agent_plan(plan_id)
    return PlanState.from_dict(row) if row is not None else None


def get_plan_history(conversation_id: str, limit: int = 20) -> list[dict[str, Any]]:
    return list_agent_plans(conversation_id, limit=limit)


def supersede_paused(conversation_id: str) -> int:
    return supersede_paused_plans(conversation_id)


def export_plan_snapshot(plan: PlanState, path: Path) -> Path:
    """Write an atomic JSON snapshot of `plan` to `path` (temp file + os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(plan.to_dict(), ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.stem}_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp:
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return path
