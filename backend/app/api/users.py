"""People search and other users' profiles."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import joinedload

from app.api.categories import category_is_known
from app.api.deps import CurrentUser, DbSession
from app.api.files import avatar_file, avatar_media_type
from app.api.outputs import recommendation_outs, to_profile
from app.models import CloseFriend, Friendship, Recommendation, User
from app.schemas import FriendDirectoryItem, ProfileOut, RecommendationOut, UserSearchOut
from app.visibility import friend_id_set, profile_visible, recommendation_readable, relation_of

router = APIRouter()


@router.get("/users/search")
def search_users(
    user: CurrentUser,
    session: DbSession,
    q: Annotated[str, Query(min_length=1, max_length=50)],
) -> list[UserSearchOut]:
    term = q.strip()
    if not term or any(ord(char) < 32 or char in "<>" for char in term):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Некорректный запрос")
    folded = term.casefold()
    username_only = folded.startswith("@")
    needle = folded[1:] if username_only else folded
    if not needle or any(ord(char) < 32 or char in "<>" for char in needle):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Некорректный запрос")
    escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    login = func.lower(User.username)
    name = func.lower(User.display_name)
    family = func.lower(func.coalesce(User.surname, ""))
    login_contains = login.like(f"%{escaped}%", escape="\\")
    name_starts = name.like(f"{escaped}%", escape="\\")
    family_starts = family.like(f"{escaped}%", escape="\\")
    if username_only:
        matched = login_contains
    else:
        matched = or_(login_contains, name == needle, name_starts, family == needle, family_starts)
    rank = case(
        (login == needle, 0),
        (name == needle, 1),
        (family == needle, 2),
        (name_starts, 3),
        else_=4,
    )
    close_ids = set(session.scalars(select(CloseFriend.friend_id).where(CloseFriend.user_id == user.id)))
    rows = session.scalars(
        select(User).where(User.id != user.id, matched).order_by(rank, name, login).limit(20)
    )
    return [
        UserSearchOut(
            public_id=row.public_id,
            username=row.username,
            display_name=row.display_name,
            surname=row.surname or "",
            relation=relation_of(session, user, row),
            is_close=row.id in close_ids,
        )
        for row in rows
    ]


@router.get("/users/{public_id}/friends")
def user_friends(public_id: uuid.UUID, viewer: CurrentUser, session: DbSession) -> list[FriendDirectoryItem]:
    owner = session.scalar(select(User).where(User.public_id == public_id))
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if owner.id != viewer.id and session.get(Friendship, (viewer.id, owner.id)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Список друзей скрыт")
    friend_ids = friend_id_set(session, owner.id)
    if not friend_ids:
        return []
    rows = session.scalars(
        select(User).where(User.id.in_(friend_ids)).order_by(User.display_name, User.username)
    ).all()
    viewer_friends = friend_id_set(session, viewer.id)
    close_ids = set(session.scalars(select(CloseFriend.friend_id).where(CloseFriend.user_id == viewer.id)))
    friends_of: dict[int, set[int]] = {}
    for user_id, friend_id in session.execute(
        select(Friendship.user_id, Friendship.friend_id).where(Friendship.user_id.in_(friend_ids))
    ):
        friends_of.setdefault(user_id, set()).add(friend_id)
    items: list[FriendDirectoryItem] = []
    for row in rows:
        relation = "self" if row.id == viewer.id else relation_of(session, viewer, row)
        mutual = 0 if row.id == viewer.id else len(friends_of.get(row.id, set()) & viewer_friends)
        items.append(
            FriendDirectoryItem(
                public_id=row.public_id,
                username=row.username,
                display_name=row.display_name,
                surname=row.surname or "",
                has_avatar=row.avatar_path is not None and profile_visible(session, viewer, row),
                relation=relation,
                is_close=row.id in close_ids,
                mutual_count=mutual,
            )
        )
    return items


@router.get("/users/{public_id}")
def user_profile(public_id: uuid.UUID, viewer: CurrentUser, session: DbSession) -> ProfileOut:
    owner = session.scalar(select(User).where(User.public_id == public_id))
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    return to_profile(session, viewer, owner)


@router.get("/users/{public_id}/recommendations")
def user_recommendations(
    public_id: uuid.UUID,
    viewer: CurrentUser,
    session: DbSession,
    category: Annotated[str | None, Query()] = None,
) -> list[RecommendationOut]:
    owner = session.scalar(select(User).where(User.public_id == public_id))
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if category is not None and not category_is_known(session, owner, category):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Неизвестная категория")
    rows = session.scalars(
        select(Recommendation)
        .options(joinedload(Recommendation.author), joinedload(Recommendation.place))
        .where(
            Recommendation.author_id == owner.id,
            recommendation_readable(viewer.id),
            *([Recommendation.category == category] if category is not None else []),
        )
        .order_by(Recommendation.created_at.desc(), Recommendation.id.desc())
    ).unique().all()
    return recommendation_outs(session, viewer.id, list(rows))


@router.get("/users/{public_id}/avatar")
def user_avatar(public_id: uuid.UUID, viewer: CurrentUser, session: DbSession) -> FileResponse:
    owner = session.scalar(select(User).where(User.public_id == public_id))
    if owner is None or not owner.avatar_path or not profile_visible(session, viewer, owner):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет")
    path = avatar_file(owner.avatar_path)
    return FileResponse(path, media_type=avatar_media_type(path))
