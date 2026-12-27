from fastapi import APIRouter, HTTPException, Request, Response

from app.core.session_cookie import attach_owner_cookie, resolve_owner_id
from app.repositories import conversation_repo
from app.schemas.chat import ConversationDTO, CreateConversationRequest

router = APIRouter()


@router.get("/conversations")
def list_conversations(request: Request, response: Response) -> dict[str, list[ConversationDTO]]:
    owner_id, is_new = resolve_owner_id(request)
    if is_new:
        attach_owner_cookie(request, response, owner_id)
    items = conversation_repo.list_conversations(owner_id=owner_id)
    return {"conversations": [ConversationDTO(**item) for item in items]}


@router.post("/conversations", response_model=ConversationDTO)
def create_conversation(body: CreateConversationRequest, request: Request, response: Response) -> ConversationDTO:
    owner_id, is_new = resolve_owner_id(request)
    if is_new:
        attach_owner_cookie(request, response, owner_id)
    return ConversationDTO(**conversation_repo.create_conversation(title=body.title, owner_id=owner_id))


@router.get("/conversations/{conversation_id}/messages")
def get_messages(conversation_id: str, request: Request, response: Response) -> dict:
    owner_id, is_new = resolve_owner_id(request)
    if is_new:
        attach_owner_cookie(request, response, owner_id)
    if not conversation_repo.conversation_exists(conversation_id, owner_id=owner_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {
        "conversation_id": conversation_id,
        "messages": conversation_repo.get_messages(conversation_id),
        "conversation_trace": conversation_repo.get_conversation_trace(conversation_id),
    }


@router.get("/conversations/{conversation_id}/trace")
def get_conversation_trace(conversation_id: str, request: Request, response: Response) -> dict:
    owner_id, is_new = resolve_owner_id(request)
    if is_new:
        attach_owner_cookie(request, response, owner_id)
    if not conversation_repo.conversation_exists(conversation_id, owner_id=owner_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation_repo.get_conversation_trace(conversation_id)
