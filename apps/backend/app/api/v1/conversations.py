from fastapi import APIRouter, HTTPException

from app.repositories import conversation_repo
from app.schemas.chat import ConversationDTO, CreateConversationRequest

router = APIRouter()


@router.get("/conversations")
def list_conversations() -> dict[str, list[ConversationDTO]]:
    items = conversation_repo.list_conversations()
    return {"conversations": [ConversationDTO(**item) for item in items]}


@router.post("/conversations", response_model=ConversationDTO)
def create_conversation(body: CreateConversationRequest) -> ConversationDTO:
    return ConversationDTO(**conversation_repo.create_conversation(title=body.title))


@router.get("/conversations/{conversation_id}/messages")
def get_messages(conversation_id: str) -> dict:
    if not conversation_repo.conversation_exists(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {
        "conversation_id": conversation_id,
        "messages": conversation_repo.get_messages(conversation_id),
    }
