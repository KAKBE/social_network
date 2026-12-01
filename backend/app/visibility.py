"""Who may see which recommendation, place and profile. Shared by the API and the notification worker."""

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.models import CloseFriend, FriendRequest, Friendship, Place, Recommendation, RecommendationAudience, User


def friend_ids_subquery(user_id: int):
    return select(Friendship.friend_id).where(Friendship.user_id == user_id)


def released_recommendation():
    """A draft or a post with a future publication time is not out yet."""
    return and_(
        Recommendation.status == "published",
        or_(Recommendation.publish_at.is_(None), Recommendation.publish_at <= func.now()),
    )


def recommendation_visible_to(viewer_id: int):
    """Author always sees the recommendation. Everyone else must be a friend inside the rule.

    «Все» is inside the friend rule, so a friend sees it on the map and in the feed.
    A stranger is not in friend_ids, so the same post stays off their map.
    """
    in_audience = exists(
        select(RecommendationAudience.user_id).where(
            RecommendationAudience.recommendation_id == Recommendation.id,
            RecommendationAudience.user_id == viewer_id,
        )
    )
    is_close = exists(
        select(CloseFriend.friend_id).where(
            CloseFriend.user_id == Recommendation.author_id,
            CloseFriend.friend_id == viewer_id,
        )
    )
    friend_rule = or_(
        Recommendation.visibility == "friends",
        Recommendation.visibility == "everyone",
        and_(Recommendation.visibility == "close", is_close),
        and_(Recommendation.visibility == "allow", in_audience),
        and_(Recommendation.visibility == "deny", ~in_audience),
    )
    return or_(
        Recommendation.author_id == viewer_id,
        and_(Recommendation.author_id.in_(friend_ids_subquery(viewer_id)), friend_rule, released_recommendation()),
    )


def recommendation_readable(viewer_id: int):
    """Profile and the open page. A published «Все» post is readable by any signed-in user."""
    return or_(
        recommendation_visible_to(viewer_id),
        and_(Recommendation.visibility == "everyone", released_recommendation()),
    )


def visible_place_ids_subquery(user_id: int):
    """A place is visible only through a recommendation the user is allowed to see."""
    return select(Recommendation.place_id).where(recommendation_visible_to(user_id))


def profile_visible(session: Session, viewer: User, owner: User) -> bool:
    if viewer.id == owner.id or owner.profile_visibility == "everyone":
        return True
    if owner.profile_visibility == "friends":
        return session.get(Friendship, (viewer.id, owner.id)) is not None
    return False


def friend_id_set(session: Session, user_id: int) -> set[int]:
    return set(session.scalars(select(Friendship.friend_id).where(Friendship.user_id == user_id)))


def relation_of(session: Session, viewer: User, other: User) -> str:
    if session.get(Friendship, (viewer.id, other.id)) is not None:
        return "friend"
    outgoing = session.scalar(
        select(FriendRequest.id).where(
            FriendRequest.from_user_id == viewer.id,
            FriendRequest.to_user_id == other.id,
            FriendRequest.status == "pending",
        )
    )
    if outgoing is not None:
        return "outgoing"
    incoming = session.scalar(
        select(FriendRequest.id).where(
            FriendRequest.from_user_id == other.id,
            FriendRequest.to_user_id == viewer.id,
            FriendRequest.status == "pending",
        )
    )
    if incoming is not None:
        return "incoming"
    return "none"


def place_still_visible(session: Session, user_id: int, place_id: int | None) -> bool:
    if place_id is None:
        return False
    return (
        session.scalar(
            select(Place.id).where(Place.id == place_id, Place.id.in_(visible_place_ids_subquery(user_id)))
        )
        is not None
    )
