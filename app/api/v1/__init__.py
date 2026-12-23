from fastapi import APIRouter

from app.api.v1 import chat, conversations, health

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(conversations.router, prefix="/api/v1", tags=["conversations"])
api_router.include_router(chat.router, prefix="/api/v1", tags=["chat"])
