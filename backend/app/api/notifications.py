"""Notifications about friends' new recommendations."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession
from app.models import FriendNotification, Place, Recommendation, User, utcnow
from app.schemas import NotificationListOut, NotificationOut

router = APIRouter()


def notification_rows(session: Session, user_id: int):
    return session.execute(
        select(FriendNotification, User.display_name, Place.name)
        .join(Recommendation, Recommendation.id == FriendNotification.recommendation_id)
        .join(User, User.id == Recommendation.author_id)
        .join(Place, Place.id == Recommendation.place_id)
        .where(FriendNotification.user_id == user_id)
        .order_by(FriendNotification.created_at.desc(), FriendNotification.id.desc())
    ).all()


@router.get("/notifications")
def list_notifications(user: CurrentUser, session: DbSession) -> NotificationListOut:
    rows = notification_rows(session, user.id)
    return NotificationListOut(
        unread=sum(1 for note, _, _ in rows if note.read_at is None),
        items=[
            NotificationOut(
                id=note.id,
                recommendation_id=note.recommendation_id,
                author_name=author_name,
                place_name=place_name,
                read=note.read_at is not None,
                created_at=note.created_at,
            )
            for note, author_name, place_name in rows
        ],
    )


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: int, user: CurrentUser, session: DbSession) -> NotificationListOut:
    note = session.get(FriendNotification, notification_id)
    if note is None or note.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Уведомление не найдено")
    if note.read_at is None:
        note.read_at = utcnow()
        session.commit()
    return list_notifications(user, session)
