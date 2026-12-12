"""Request dependencies: database session, signed-in user and client address."""

import ipaddress
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.models import AuthSession, User, utcnow

DbSession = Annotated[Session, Depends(get_session)]


def session_cutoff():
    return utcnow() - timedelta(days=settings.session_ttl_days)


bearer_scheme = HTTPBearer(
    auto_error=False,
    description="Токен из ответа POST /api/auth/login. Вставляйте только сам токен, без слова Bearer.",
)


def current_auth(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> AuthSession:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нужен вход")
    auth = session.get(AuthSession, credentials.credentials.strip())
    if auth is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Сессия не найдена")
    if auth.created_at <= session_cutoff():
        session.delete(auth)
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Сессия истекла, войдите снова")
    return auth


CurrentAuth = Annotated[AuthSession, Depends(current_auth)]


def current_user(auth: CurrentAuth, session: DbSession) -> User:
    user = session.get(User, auth.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь не найден")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def client_address(request: Request) -> str:
    """The peer address; behind the local Vite proxy, the address the proxy appended to X-Forwarded-For."""
    peer = request.client.host if request.client else ""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded and is_loopback(peer):
        return forwarded.split(",")[-1].strip()
    return peer


def is_loopback(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    # Python before 3.13 does not treat ::ffff:127.0.0.1 from a dual-stack listener as loopback.
    mapped = getattr(ip, "ipv4_mapped", None)
    return (mapped or ip).is_loopback
