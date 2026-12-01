"""Built-in and custom recommendation categories of a profile."""

from typing import assert_never

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.deps import CurrentUser, DbSession
from app.api.files import remove_photo_file
from app.models import ProfileCategory, Recommendation, RecommendationAudience, RecommendationPhoto, User
from app.schemas import PLACE_CATEGORIES, PLACE_CATEGORY_LABELS, CategoryManageIn, CategoryOut, CategoryTitleIn

router = APIRouter()


CUSTOM_CATEGORY_LIMIT = 12


def reserved_category_title(title: str) -> bool:
    folded = title.casefold()
    slugs = {item.casefold() for item in PLACE_CATEGORIES}
    labels = {label.casefold() for label in PLACE_CATEGORY_LABELS.values()}
    return folded in slugs or folded in labels


def find_custom_category(session: Session, user: User, title: str) -> ProfileCategory | None:
    return session.scalar(
        select(ProfileCategory).where(ProfileCategory.owner_id == user.id, ProfileCategory.title == title)
    )


def category_is_known(session: Session, owner: User, category: str) -> bool:
    if category in PLACE_CATEGORIES:
        return True
    return find_custom_category(session, owner, category) is not None


def assignable_category(session: Session, user: User, category: str | None) -> str | None:
    if category is None or category in PLACE_CATEGORIES:
        return category
    if find_custom_category(session, user, category) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такой категории нет")
    return category


def owned_custom_category(session: Session, user: User, title: str) -> ProfileCategory:
    row = find_custom_category(session, user, title)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Такой категории нет")
    return row


def author_category_rows(session: Session, user: User, category: str) -> list[Recommendation]:
    if not category_is_known(session, user, category):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Такой категории нет")
    return list(
        session.scalars(
            select(Recommendation)
            .options(joinedload(Recommendation.place))
            .where(Recommendation.author_id == user.id, Recommendation.category == category)
        )
        .unique()
        .all()
    )


def delete_owned_recommendation(session: Session, row: Recommendation) -> list[str]:
    photos = session.scalars(
        select(RecommendationPhoto.stored_name).where(RecommendationPhoto.recommendation_id == row.id)
    ).all()
    place = row.place
    others = session.scalar(
        select(func.count())
        .select_from(Recommendation)
        .where(Recommendation.place_id == place.id, Recommendation.id != row.id)
    )
    session.delete(row)
    session.flush()
    if not others:
        session.delete(place)
    return list(photos)


@router.get("/me/categories")
def my_categories(user: CurrentUser, session: DbSession) -> list[CategoryOut]:
    rows = session.scalars(
        select(ProfileCategory).where(ProfileCategory.owner_id == user.id).order_by(ProfileCategory.id)
    )
    return [CategoryOut(id=row.id, title=row.title) for row in rows]


@router.post("/me/categories", status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryTitleIn, user: CurrentUser, session: DbSession) -> CategoryOut:
    if reserved_category_title(body.title):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Это название уже занято")
    existing = session.scalars(select(ProfileCategory).where(ProfileCategory.owner_id == user.id)).all()
    if any(row.title.casefold() == body.title.casefold() for row in existing):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такая категория уже есть")
    if len(existing) >= CUSTOM_CATEGORY_LIMIT:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Категорий уже достаточно")
    row = ProfileCategory(owner_id=user.id, title=body.title)
    session.add(row)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такая категория уже есть") from None
    return CategoryOut(id=row.id, title=row.title)


@router.patch("/me/categories/{category}")
def rename_category(category: str, body: CategoryTitleIn, user: CurrentUser, session: DbSession) -> CategoryOut:
    row = owned_custom_category(session, user, category)
    if body.title == row.title:
        return CategoryOut(id=row.id, title=row.title)
    if reserved_category_title(body.title):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Это название уже занято")
    others = session.scalars(
        select(ProfileCategory).where(ProfileCategory.owner_id == user.id, ProfileCategory.id != row.id)
    ).all()
    if any(item.title.casefold() == body.title.casefold() for item in others):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такая категория уже есть")
    session.execute(
        update(Recommendation)
        .where(Recommendation.author_id == user.id, Recommendation.category == row.title)
        .values(category=body.title)
    )
    row.title = body.title
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такая категория уже есть") from None
    return CategoryOut(id=row.id, title=row.title)


@router.delete("/me/categories/{category}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category: str, user: CurrentUser, session: DbSession) -> Response:
    row = owned_custom_category(session, user, category)
    session.execute(
        update(Recommendation)
        .where(Recommendation.author_id == user.id, Recommendation.category == row.title)
        .values(category=None)
    )
    session.delete(row)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/categories/{category}")
def manage_category(category: str, body: CategoryManageIn, user: CurrentUser, session: DbSession) -> dict[str, int]:
    rows = author_category_rows(session, user, category)
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "В этой категории нет рекомендаций")
    photo_names: list[str] = []
    match body.action:
        case "visibility":
            if body.visibility is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Выберите, кто видит")
            chosen = body.visibility
            ids = [row.id for row in rows]
            session.execute(delete(RecommendationAudience).where(RecommendationAudience.recommendation_id.in_(ids)))
            for row in rows:
                row.visibility = chosen
        case "clear":
            for row in rows:
                row.category = None
        case "delete":
            for row in rows:
                photo_names.extend(delete_owned_recommendation(session, row))
            if category not in PLACE_CATEGORIES:
                session.delete(owned_custom_category(session, user, category))
        case _ as unreachable:
            assert_never(unreachable)
    changed = len(rows)
    session.commit()
    for name in photo_names:
        remove_photo_file(name)
    return {"changed": changed}
