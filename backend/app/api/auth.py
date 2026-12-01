"""Registration, login and logout."""

import math
import secrets

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import login_limit
from app.api.deps import CurrentAuth, DbSession, client_address, session_cutoff
from app.models import AuthSession, User
from app.schemas import LoginIn, RegisterIn, TokenOut
from app.security import hash_password, new_token, verify_password

router = APIRouter()


def issue_token(session: Session, user: User) -> TokenOut:
    session.execute(
        delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.created_at <= session_cutoff())
    )
    token = new_token()
    session.add(AuthSession(token=token, user_id=user.id))
    session.commit()
    return TokenOut(token=token)


def new_username(session: Session) -> str:
    for _ in range(20):
        candidate = f"user{secrets.randbelow(100_000_000):08d}"
        taken = session.scalar(select(User.id).where(User.username == candidate))
        if taken is None:
            return candidate
    raise HTTPException(status.HTTP_409_CONFLICT, "Не удалось подобрать username")


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, session: DbSession) -> TokenOut:
    if session.scalar(select(User.id).where(User.login == body.login)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Такой логин уже занят")
    username = body.username if body.username is not None else new_username(session)
    if session.scalar(select(User.id).where(User.username == username)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Такой username уже занят")
    user = User(
        login=body.login,
        username=username,
        display_name=body.display_name,
        password_hash=hash_password(body.password),
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Такой логин или username уже занят") from None
    return issue_token(session, user)


UNKNOWN_LOGIN_HASH = hash_password(secrets.token_urlsafe(16))


@router.post("/auth/login")
def login(body: LoginIn, request: Request, session: DbSession) -> TokenOut:
    address = client_address(request)
    wait_s = login_limit.retry_after(address, body.login)
    if wait_s:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Слишком много попыток входа. Попробуйте через {math.ceil(wait_s / 60)} мин.",
            headers={"Retry-After": str(wait_s)},
        )
    user = session.scalar(select(User).where(User.login == body.login))
    # Unknown logins still pay for a hash so the response time does not reveal which logins exist.
    stored = user.password_hash if user is not None else UNKNOWN_LOGIN_HASH
    if not verify_password(body.password, stored) or user is None:
        login_limit.record_failure(address, body.login)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный логин или пароль")
    login_limit.forget(address, body.login)
    return issue_token(session, user)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(auth: CurrentAuth, session: DbSession) -> None:
    session.delete(auth)
    session.commit()
