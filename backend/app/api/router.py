"""
Aggregates all versioned API route modules.

Each feature area (health, documents, chat) owns its own ``APIRouter``;
this module mounts them under the shared ``/api/v1`` prefix in ``main.py``.
"""

from fastapi import APIRouter

from app.api.routes import auth, chat, documents, health

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(health.router)
api_router.include_router(documents.router)
api_router.include_router(chat.router)
