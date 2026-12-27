"""Chat endpoints: standard JSON and real-time Server-Sent Events (SSE) stream."""
from __future__ import annotations

import asyncio
import json
import threading
from typing import AsyncIterator

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

from app.core.session_cookie import attach_owner_cookie, resolve_owner_id
from app.repositories import conversation_repo
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import run_chat_pipeline

router = APIRouter()


def _start_turn(body: ChatRequest, owner_id: str) -> tuple[str, str, list[dict], dict]:
    """Chuẩn bị một lượt chat: lấy hoặc tạo hội thoại thuộc `owner_id`, đọc lịch sử, lưu tin nhắn của khách."""
    message = body.message.strip()
    conv_id = body.conversation_id
    is_new = not conv_id or not conversation_repo.conversation_exists(conv_id, owner_id=owner_id)
    if is_new:
        conv_id = conversation_repo.create_conversation(title=message[:50], owner_id=owner_id)["id"]

    history = conversation_repo.get_messages(conv_id)
    user_msg = conversation_repo.append_message(conv_id, "user", message, trace=None)
    if not is_new and not history:
        conversation_repo.update_conversation_title(conv_id, message[:50])
    return conv_id, message, history, user_msg


def _turn_payload(conv_id: str, user_msg: dict, reply: str, trace: dict) -> dict:
    assistant_msg = conversation_repo.append_message(conv_id, "assistant", reply, trace=trace)
    return {
        "conversation_id": conv_id,
        "user_message": user_msg,
        "assistant_message": assistant_msg,
        "trace": trace,
        "conversation_trace": conversation_repo.get_conversation_trace(conv_id),
    }


@router.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest, request: Request, response: Response) -> dict:
    owner_id, is_new = resolve_owner_id(request)
    if is_new:
        attach_owner_cookie(request, response, owner_id)
    conv_id, message, history, user_msg = _start_turn(body, owner_id)
    reply, trace = run_chat_pipeline(conv_id, message, history, owner_id=owner_id)
    return _turn_payload(conv_id, user_msg, reply, trace)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat/stream")
async def chat_stream(body: ChatRequest, request: Request) -> StreamingResponse:
    owner_id, is_new = resolve_owner_id(request)
    conv_id, message, history, user_msg = _start_turn(body, owner_id)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

    def emit(event: str, payload: dict) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, (event, payload))

    def worker() -> None:
        try:
            reply, trace = run_chat_pipeline(
                conv_id,
                message,
                history,
                owner_id=owner_id,
                on_step=lambda step: emit("step", step),
            )
            emit("done", _turn_payload(conv_id, user_msg, reply, trace))
        except Exception as exc:
            emit("error", {"message": f"{type(exc).__name__}: {exc}"})
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=worker, daemon=True).start()

    async def event_gen() -> AsyncIterator[str]:
        yield _sse("start", {"conversation_id": conv_id, "user_message": user_msg})
        while (item := await queue.get()) is not None:
            yield _sse(*item)

    streaming = StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
    if is_new:
        attach_owner_cookie(request, streaming, owner_id)
    return streaming
