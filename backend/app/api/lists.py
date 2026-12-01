"""Favorite lists with saved place snapshots."""

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.deps import CurrentUser, DbSession
from app.models import Place, PlaceList, PlaceListItem, User
from app.schemas import AddPlaceIn, PlaceListIn, PlaceListOut, SavedPlaceOut
from app.visibility import place_still_visible

router = APIRouter()


def saved_place_item(list_id: int, place: Place) -> PlaceListItem:
    return PlaceListItem(
        list_id=list_id,
        place_id=place.id,
        name=place.name,
        address=place.address,
        lat=place.lat,
        lon=place.lon,
    )


def to_saved_place(session: Session, user_id: int, item: PlaceListItem) -> SavedPlaceOut:
    if place_still_visible(session, user_id, item.place_id) and item.place is not None:
        place = item.place
        return SavedPlaceOut(
            id=place.id,
            item_id=item.id,
            name=place.name,
            address=place.address,
            lat=place.lat,
            lon=place.lon,
            city=place.city,
            limited=False,
        )
    return SavedPlaceOut(
        id=item.place_id,
        item_id=item.id,
        name=item.name,
        address=item.address,
        lat=item.lat,
        lon=item.lon,
        limited=True,
    )


def load_list_out(session: Session, place_list: PlaceList, user: User) -> PlaceListOut:
    items = session.scalars(
        select(PlaceListItem)
        .options(joinedload(PlaceListItem.place))
        .where(PlaceListItem.list_id == place_list.id)
        .order_by(PlaceListItem.added_at.desc())
    )
    return PlaceListOut(
        id=place_list.id,
        title=place_list.title,
        places=[to_saved_place(session, user.id, item) for item in items],
    )


def owned_list(session: Session, list_id: int, user: User) -> PlaceList:
    place_list = session.get(PlaceList, list_id)
    if place_list is None or place_list.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Подборка не найдена")
    return place_list


@router.get("/lists")
def lists(user: CurrentUser, session: DbSession) -> list[PlaceListOut]:
    rows = session.scalars(select(PlaceList).where(PlaceList.owner_id == user.id).order_by(PlaceList.id))
    return [load_list_out(session, pl, user) for pl in rows]


@router.post("/lists", status_code=status.HTTP_201_CREATED)
def create_list(body: PlaceListIn, user: CurrentUser, session: DbSession) -> PlaceListOut:
    existing = session.scalar(
        select(PlaceList).where(PlaceList.owner_id == user.id, PlaceList.title == body.title)
    )
    if existing is not None:
        return load_list_out(session, existing, user)
    place_list = PlaceList(owner_id=user.id, title=body.title)
    session.add(place_list)
    session.commit()
    return load_list_out(session, place_list, user)


@router.patch("/lists/{list_id}")
def rename_list(list_id: int, body: PlaceListIn, user: CurrentUser, session: DbSession) -> PlaceListOut:
    place_list = owned_list(session, list_id, user)
    taken = session.scalar(
        select(PlaceList).where(
            PlaceList.owner_id == user.id,
            PlaceList.title == body.title,
            PlaceList.id != place_list.id,
        )
    )
    if taken is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такое название уже есть")
    place_list.title = body.title
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такое название уже есть") from None
    return load_list_out(session, place_list, user)


@router.delete("/lists/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_list(list_id: int, user: CurrentUser, session: DbSession) -> Response:
    place_list = owned_list(session, list_id, user)
    session.delete(place_list)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/lists/{list_id}/places")
def add_place_to_list(list_id: int, body: AddPlaceIn, user: CurrentUser, session: DbSession) -> PlaceListOut:
    place_list = owned_list(session, list_id, user)
    place = session.get(Place, body.place_id)
    if place is None or not place_still_visible(session, user.id, place.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Место не найдено")
    existing = session.scalar(
        select(PlaceListItem).where(PlaceListItem.list_id == place_list.id, PlaceListItem.place_id == place.id)
    )
    if existing is None:
        session.add(saved_place_item(place_list.id, place))
        session.commit()
    return load_list_out(session, place_list, user)


@router.delete("/lists/{list_id}/places/{place_id}")
def remove_place_from_list(list_id: int, place_id: int, user: CurrentUser, session: DbSession) -> PlaceListOut:
    place_list = owned_list(session, list_id, user)
    item = session.scalar(
        select(PlaceListItem).where(PlaceListItem.list_id == place_list.id, PlaceListItem.place_id == place_id)
    )
    if item is not None:
        session.delete(item)
        session.commit()
    return load_list_out(session, place_list, user)


@router.delete("/lists/{list_id}/items/{item_id}")
def remove_saved_item(list_id: int, item_id: int, user: CurrentUser, session: DbSession) -> PlaceListOut:
    place_list = owned_list(session, list_id, user)
    item = session.get(PlaceListItem, item_id)
    if item is not None and item.list_id == place_list.id:
        session.delete(item)
        session.commit()
    return load_list_out(session, place_list, user)
