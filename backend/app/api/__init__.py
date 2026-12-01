"""HTTP API under /api, assembled from one router per area."""

from fastapi import APIRouter

from app.api import auth, categories, friends, geocode, lists, me, notifications, recommendations, system, users

router = APIRouter(prefix="/api")
for area in (system, auth, me, users, friends, recommendations, categories, notifications, geocode, lists):
    router.include_router(area.router)
