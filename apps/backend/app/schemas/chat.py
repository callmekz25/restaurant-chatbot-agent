"""Pydantic v2 request and response schemas."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(..., min_length=1, max_length=2000)


class CreateConversationRequest(BaseModel):
    title: str = Field(default="Cuộc trò chuyện mới", min_length=1, max_length=80)


class TraceStep(BaseModel):
    step_id: str
    parent_id: str | None = None
    turn: int | None = None
    trace_id: str | None = None
    type: str
    name: str
    status: str
    duration_ms: float
    usage: dict[str, Any] | None = None
    input: Any = None
    output: Any = None
    timestamp: str


class ExecutionTrace(BaseModel):
    trace_id: str | None = None
    conversation_id: str | None = None
    turn_count: int | None = None
    stop_reason: str
    model: str
    total_duration_ms: float
    total_tokens: int | None = None
    usage: dict[str, Any] | None = None
    step_count: int
    error_code: str | None = None
    steps: list[TraceStep]


class MessageDTO(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    trace: ExecutionTrace | None = None
    created_at: str


class ConversationDTO(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class ChatResponse(BaseModel):
    conversation_id: str
    user_message: MessageDTO
    assistant_message: MessageDTO
    trace: ExecutionTrace
    conversation_trace: ExecutionTrace | None = None
