"""Feed, recommendation pages, publishing, likes and photos."""

import secrets
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session, joinedload

from app.api.categories import assignable_category, delete_owned_recommendation
from app.api.deps import CurrentUser, DbSession
from app.api.files import (
    MAX_RECOMMENDATION_PHOTOS,
    PHOTO_SUFFIXES,
    commit_named,
    read_named,
    remove_named,
    remove_photo_file,
    save_named,
)
from app.api.lists import owned_list, saved_place_item
from app.api.outputs import recommendation_outs
from app.images import MAX_BYTES, ImageRejected, inspect_image
from app.models import (
    Friendship,
    Place,
    PlaceListItem,
    Recommendation,
    RecommendationAudience,
    RecommendationLike,
    RecommendationPhoto,
    RecommendationView,
    User,
)
from app.notify import enqueue
from app.schemas import RecommendationIn, RecommendationOut, RecommendationUpdate
from app.security import LOGIN_PATTERN
from app.visibility import recommendation_readable, recommendation_visible_to

router = APIRouter()


@router.get("/feed")
def feed(
    user: CurrentUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    unseen: bool = False,
    city: Annotated[str, Query(max_length=120)] = "",
    author: Annotated[str, Query(max_length=80)] = "",
) -> list[RecommendationOut]:
    city = " ".join(city.split())
    author = author.strip()
    if any(ord(ch) < 32 or ch in "<>" for ch in city):
        return []
    if author and not LOGIN_PATTERN.fullmatch(author):
        return []
    filters = [recommendation_visible_to(user.id)]
    if unseen:
        already_seen = exists(
            select(RecommendationView.recommendation_id).where(
                RecommendationView.user_id == user.id,
                RecommendationView.recommendation_id == Recommendation.id,
            )
        )
        filters.append(Recommendation.author_id != user.id)
        filters.append(~already_seen)
    if city:
        filters.append(Recommendation.place.has(Place.city == city))
    if author:
        filters.append(Recommendation.author.has(User.username == author))
    rows = session.scalars(
        select(Recommendation)
        .options(joinedload(Recommendation.author), joinedload(Recommendation.place))
        .where(*filters)
        .order_by(Recommendation.created_at.desc(), Recommendation.id.desc())
        .limit(limit)
    )
    return recommendation_outs(session, user.id, list(rows))


def remember_view(session: Session, user_id: int, recommendation_id: int) -> None:
    if session.get(RecommendationView, (user_id, recommendation_id)) is None:
        session.add(RecommendationView(user_id=user_id, recommendation_id=recommendation_id))
        session.commit()


@router.get("/recommendations/{recommendation_id}")
def recommendation_page(recommendation_id: int, user: CurrentUser, session: DbSession) -> RecommendationOut:
    row = session.scalar(
        select(Recommendation)
        .options(joinedload(Recommendation.author), joinedload(Recommendation.place))
        .where(Recommendation.id == recommendation_id, recommendation_readable(user.id))
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рекомендация не найдена")
    remember_view(session, user.id, row.id)
    return recommendation_outs(session, user.id, [row])[0]


@router.post("/recommendations/{recommendation_id}/publish")
def publish_recommendation(recommendation_id: int, user: CurrentUser, session: DbSession) -> RecommendationOut:
    row = visible_recommendation(session, recommendation_id, user)
    if row.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Публикует автор")
    if row.status != "draft":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Это не черновик")
    row.status = "published"
    row.publish_at = None
    enqueue(session, row)
    session.commit()
    return recommendation_outs(session, user.id, [row])[0]


def author_recommendation(session: Session, recommendation_id: int, user: User) -> Recommendation:
    row = visible_recommendation(session, recommendation_id, user)
    if row.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Меняет автор")
    return row


@router.patch("/recommendations/{recommendation_id}")
def update_recommendation(
    recommendation_id: int, body: RecommendationUpdate, user: CurrentUser, session: DbSession
) -> RecommendationOut:
    row = author_recommendation(session, recommendation_id, user)
    if body.visibility in {"friends", "close", "everyone", "self"} and body.audience:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Список нужен только для выбранных пользователей")
    selected = audience_friends(session, user, body.audience) if body.visibility in {"allow", "deny"} else []
    row.text = body.text
    row.place.name = body.name
    row.visibility = body.visibility
    row.category = assignable_category(session, user, body.category)
    session.execute(delete(RecommendationAudience).where(RecommendationAudience.recommendation_id == row.id))
    session.flush()
    for friend in selected:
        session.add(RecommendationAudience(recommendation_id=row.id, user_id=friend.id))
    session.commit()
    return recommendation_outs(session, user.id, [row])[0]


@router.delete("/recommendations/{recommendation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recommendation(recommendation_id: int, user: CurrentUser, session: DbSession) -> Response:
    row = author_recommendation(session, recommendation_id, user)
    photos = delete_owned_recommendation(session, row)
    session.commit()
    for name in photos:
        remove_photo_file(name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/recommendations/{recommendation_id}/like")
def toggle_like(recommendation_id: int, user: CurrentUser, session: DbSession) -> RecommendationOut:
    row = session.scalar(
        select(Recommendation)
        .options(joinedload(Recommendation.author), joinedload(Recommendation.place))
        .where(Recommendation.id == recommendation_id, recommendation_visible_to(user.id))
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рекомендация не найдена")
    existing = session.get(RecommendationLike, (user.id, row.id))
    if existing is None:
        session.add(RecommendationLike(user_id=user.id, recommendation_id=row.id))
    else:
        session.delete(existing)
    session.commit()
    return recommendation_outs(session, user.id, [row])[0]


def readable_recommendation(session: Session, recommendation_id: int, user: User) -> Recommendation:
    row = session.scalar(
        select(Recommendation)
        .options(joinedload(Recommendation.author), joinedload(Recommendation.place))
        .where(Recommendation.id == recommendation_id, recommendation_readable(user.id))
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рекомендация не найдена")
    return row


def visible_recommendation(session: Session, recommendation_id: int, user: User) -> Recommendation:
    row = session.scalar(
        select(Recommendation)
        .options(joinedload(Recommendation.author), joinedload(Recommendation.place))
        .where(Recommendation.id == recommendation_id, recommendation_visible_to(user.id))
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рекомендация не найдена")
    return row


@router.post("/recommendations/{recommendation_id}/photos")
async def add_recommendation_photo(
    recommendation_id: int,
    user: CurrentUser,
    session: DbSession,
    file: Annotated[UploadFile, File()],
) -> RecommendationOut:
    row = visible_recommendation(session, recommendation_id, user)
    if row.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Фото добавляет автор")
    count = session.scalar(
        select(func.count())
        .select_from(RecommendationPhoto)
        .where(RecommendationPhoto.recommendation_id == row.id)
    )
    if count >= MAX_RECOMMENDATION_PHOTOS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Можно приложить не больше 5 фотографий")
    if Path(file.filename or "").suffix.lower() not in PHOTO_SUFFIXES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Нужна фотография JPEG, PNG или WebP")
    data = await file.read(MAX_BYTES + 1)
    await file.close()
    try:
        extension = inspect_image(data)
    except ImageRejected as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    name = f"{secrets.token_hex(16)}.{extension}"
    save_named("recommendations", name, data)
    session.add(RecommendationPhoto(recommendation_id=row.id, stored_name=name, position=int(count)))
    commit_named(session, "recommendations", name)
    return recommendation_outs(session, user.id, [row])[0]


@router.put("/recommendations/{recommendation_id}/photos/{photo_id}")
async def replace_recommendation_photo(
    recommendation_id: int,
    photo_id: int,
    user: CurrentUser,
    session: DbSession,
    file: Annotated[UploadFile, File()],
) -> RecommendationOut:
    row = visible_recommendation(session, recommendation_id, user)
    if row.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Фото меняет автор")
    photo = session.get(RecommendationPhoto, photo_id)
    if photo is None or photo.recommendation_id != row.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет")
    if Path(file.filename or "").suffix.lower() not in PHOTO_SUFFIXES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Нужна фотография JPEG, PNG или WebP")
    data = await file.read(MAX_BYTES + 1)
    await file.close()
    try:
        extension = inspect_image(data)
    except ImageRejected as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    name = f"{secrets.token_hex(16)}.{extension}"
    save_named("recommendations", name, data)
    previous = photo.stored_name
    photo.stored_name = name
    commit_named(session, "recommendations", name)
    remove_named("recommendations", previous)
    return recommendation_outs(session, user.id, [row])[0]


@router.get("/recommendations/{recommendation_id}/photos/{photo_id}")
def recommendation_photo(
    recommendation_id: int, photo_id: int, user: CurrentUser, session: DbSession
) -> Response:
    readable_recommendation(session, recommendation_id, user)
    photo = session.get(RecommendationPhoto, photo_id)
    if photo is None or photo.recommendation_id != recommendation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет")
    data, media_type = read_named("recommendations", photo.stored_name)
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "no-store"})


def audience_friends(session: Session, user: User, usernames: list[str]) -> list[User]:
    found: list[User] = []
    seen: set[int] = set()
    for username in usernames:
        friend = session.scalar(select(User).where(User.username == username))
        if friend is None or friend.id == user.id or session.get(Friendship, (user.id, friend.id)) is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "В список можно добавить только друзей")
        if friend.id not in seen:
            found.append(friend)
            seen.add(friend.id)
    return found


@router.post("/recommendations", status_code=status.HTTP_201_CREATED)
def create_recommendation(body: RecommendationIn, user: CurrentUser, session: DbSession) -> RecommendationOut:
    if body.visibility in {"friends", "close", "everyone", "self"} and body.audience:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Список нужен только для выбранных пользователей")
    if body.draft and body.publish_at is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "У черновика нет времени публикации")
    place_list = owned_list(session, body.list_id, user) if body.list_id is not None else None
    selected = audience_friends(session, user, body.audience) if body.visibility in {"allow", "deny"} else []
    place = Place(
        name=body.name,
        address=body.address,
        lat=body.lat,
        lon=body.lon,
        created_by=user.id,
        point_corrected=body.point_corrected,
        city=body.city,
    )
    session.add(place)
    session.flush()
    rec = Recommendation(
        author_id=user.id,
        place_id=place.id,
        text=body.text,
        visibility=body.visibility,
        category=assignable_category(session, user, body.category),
        status="draft" if body.draft else "published",
        publish_at=None if body.draft else body.publish_at,
    )
    session.add(rec)
    session.flush()
    for friend in selected:
        session.add(RecommendationAudience(recommendation_id=rec.id, user_id=friend.id))
    if place_list is not None and session.scalar(
        select(PlaceListItem).where(PlaceListItem.list_id == place_list.id, PlaceListItem.place_id == place.id)
    ) is None:
        session.add(saved_place_item(place_list.id, place))
    enqueue(session, rec)
    session.commit()
    session.refresh(rec, ["author", "place"])
    return recommendation_outs(session, user.id, [rec])[0]
