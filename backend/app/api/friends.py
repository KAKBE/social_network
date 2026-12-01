"""Friend requests, replies to them and close friends."""

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import CurrentUser, DbSession
from app.models import CloseFriend, FriendReply, FriendRequest, Friendship, User, utcnow
from app.schemas import CloseFriendIn, FriendOut, FriendReplyOut, FriendRequestIn, FriendRequestOut
from app.security import LOGIN_PATTERN
from app.visibility import friend_ids_subquery

router = APIRouter()


def pending_between(session: Session, left_id: int, right_id: int) -> FriendRequest | None:
    return session.scalar(
        select(FriendRequest).where(
            FriendRequest.status == "pending",
            or_(
                and_(FriendRequest.from_user_id == left_id, FriendRequest.to_user_id == right_id),
                and_(FriendRequest.from_user_id == right_id, FriendRequest.to_user_id == left_id),
            ),
        )
    )


@router.post("/friend-requests", status_code=status.HTTP_201_CREATED)
def create_friend_request(body: FriendRequestIn, user: CurrentUser, session: DbSession) -> FriendRequestOut:
    target = session.scalar(select(User).where(User.username == body.username))
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if target.id == user.id or session.get(Friendship, (user.id, target.id)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Заявка не нужна")
    if pending_between(session, user.id, target.id) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Заявка уже отправлена")
    row = FriendRequest(from_user_id=user.id, to_user_id=target.id, status="pending")
    session.add(row)
    session.commit()
    session.refresh(row)
    return FriendRequestOut(
        id=row.id, public_id=target.public_id, username=target.username, display_name=target.display_name
    )


@router.get("/friend-requests")
def incoming_friend_requests(user: CurrentUser, session: DbSession) -> list[FriendRequestOut]:
    rows = session.scalars(
        select(FriendRequest)
        .options(joinedload(FriendRequest.from_user))
        .where(FriendRequest.to_user_id == user.id, FriendRequest.status == "pending")
        .order_by(FriendRequest.id)
    )
    return [
        FriendRequestOut(
            id=row.id,
            public_id=row.from_user.public_id,
            username=row.from_user.username,
            display_name=row.from_user.display_name,
        )
        for row in rows
    ]


def own_pending_request(session: Session, request_id: int, user: User) -> FriendRequest:
    row = session.get(FriendRequest, request_id)
    if row is None or row.status != "pending":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Заявка не найдена")
    if row.to_user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Эту заявку может решить только получатель")
    return row


@router.post("/friend-requests/{request_id}/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_friend_request(request_id: int, user: CurrentUser, session: DbSession) -> Response:
    row = own_pending_request(session, request_id, user)
    row.status = "accepted"
    session.add(Friendship(user_id=row.from_user_id, friend_id=row.to_user_id))
    session.add(Friendship(user_id=row.to_user_id, friend_id=row.from_user_id))
    session.add(FriendReply(user_id=row.from_user_id, actor_id=user.id, request_id=row.id))
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/friend-requests/{request_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
def reject_friend_request(request_id: int, user: CurrentUser, session: DbSession) -> Response:
    row = own_pending_request(session, request_id, user)
    row.status = "rejected"
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def friend_reply_outs(session: Session, user_id: int) -> list[FriendReplyOut]:
    rows = session.execute(
        select(FriendReply, User)
        .join(User, User.id == FriendReply.actor_id)
        .where(FriendReply.user_id == user_id, FriendReply.read_at.is_(None))
        .order_by(FriendReply.created_at.desc(), FriendReply.id.desc())
    ).all()
    return [
        FriendReplyOut(
            id=reply.id,
            public_id=actor.public_id,
            username=actor.username,
            display_name=actor.display_name,
            surname=actor.surname or "",
        )
        for reply, actor in rows
    ]


@router.get("/friend-replies")
def list_friend_replies(user: CurrentUser, session: DbSession) -> list[FriendReplyOut]:
    return friend_reply_outs(session, user.id)


@router.post("/friend-replies/{reply_id}/read")
def read_friend_reply(reply_id: int, user: CurrentUser, session: DbSession) -> list[FriendReplyOut]:
    reply = session.get(FriendReply, reply_id)
    if reply is None or reply.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Уведомление не найдено")
    if reply.read_at is None:
        reply.read_at = utcnow()
        session.commit()
    return friend_reply_outs(session, user.id)


def friend_user(session: Session, user: User, username: str) -> User:
    if not LOGIN_PATTERN.fullmatch(username):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Друг не найден")
    friend = session.scalar(select(User).where(User.username == username))
    if friend is None or session.get(Friendship, (user.id, friend.id)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Друг не найден")
    return friend


@router.get("/friends")
def friends(user: CurrentUser, session: DbSession) -> list[FriendOut]:
    close_ids = set(session.scalars(select(CloseFriend.friend_id).where(CloseFriend.user_id == user.id)))
    rows = session.scalars(
        select(User).where(User.id.in_(friend_ids_subquery(user.id))).order_by(User.display_name)
    )
    return [
        FriendOut(id=row.id, username=row.username, display_name=row.display_name, is_close=row.id in close_ids)
        for row in rows
    ]


@router.put("/friends/{username}/close", status_code=status.HTTP_204_NO_CONTENT)
def set_close_friend(username: str, body: CloseFriendIn, user: CurrentUser, session: DbSession) -> Response:
    friend = friend_user(session, user, username)
    mark = session.get(CloseFriend, (user.id, friend.id))
    if body.close and mark is None:
        session.add(CloseFriend(user_id=user.id, friend_id=friend.id))
    if not body.close and mark is not None:
        session.delete(mark)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
