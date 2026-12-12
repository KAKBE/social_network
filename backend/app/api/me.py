"""The signed-in user's own profile, password and avatar."""

import secrets
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentAuth, CurrentUser, DbSession
from app.api.files import commit_named, read_named, remove_named, save_named
from app.api.outputs import to_me
from app.images import MAX_BYTES, ImageRejected, inspect_image
from app.models import AuthSession, User
from app.schemas import MeOut, PasswordChangeIn, ProfileUpdate
from app.security import hash_password, verify_password

router = APIRouter()


@router.get("/me")
def me(user: CurrentUser) -> MeOut:
    return to_me(user)


@router.patch("/me")
def update_me(body: ProfileUpdate, user: CurrentUser, session: DbSession) -> MeOut:
    changes = body.model_dump(exclude_unset=True)
    if "username" in changes and changes["username"] != user.username:
        taken = session.scalar(select(User.id).where(User.username == changes["username"]))
        if taken is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Такой username уже занят")
    for field, value in changes.items():
        setattr(user, field, value)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Такой username уже занят") from None
    session.refresh(user)
    return to_me(user)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: PasswordChangeIn, auth: CurrentAuth, user: CurrentUser, session: DbSession) -> None:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный текущий пароль")
    user.password_hash = hash_password(body.password)
    session.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.token != auth.token))
    session.commit()


@router.post("/me/avatar")
async def upload_avatar(
    user: CurrentUser,
    session: DbSession,
    file: Annotated[UploadFile, File()],
) -> MeOut:
    data = await file.read(MAX_BYTES + 1)
    await file.close()
    try:
        extension = inspect_image(data)
    except ImageRejected as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    name = f"{secrets.token_hex(16)}.{extension}"
    save_named("avatars", name, data)
    previous = user.avatar_path
    user.avatar_path = name
    commit_named(session, "avatars", name)
    if previous:
        remove_named("avatars", previous)
    return to_me(user)


@router.get("/me/avatar")
def my_avatar(user: CurrentUser) -> Response:
    if not user.avatar_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет")
    data, media_type = read_named("avatars", user.avatar_path)
    return Response(content=data, media_type=media_type)
