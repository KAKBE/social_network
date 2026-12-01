"""Conversion of database rows into API responses."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    CloseFriend,
    Friendship,
    Place,
    Recommendation,
    RecommendationAudience,
    RecommendationLike,
    RecommendationPhoto,
    User,
)
from app.schemas import MeOut, PhotoOut, PlaceOut, ProfileOut, ProfilePerson, RecommendationOut, UserOut
from app.visibility import friend_id_set, profile_visible, recommendation_visible_to, relation_of


def to_user_out(user: User) -> UserOut:
    return UserOut(id=user.id, public_id=user.public_id, username=user.username, display_name=user.display_name)


def to_me(user: User) -> MeOut:
    return MeOut(
        id=user.id,
        public_id=user.public_id,
        login=user.login,
        username=user.username,
        display_name=user.display_name,
        surname=user.surname or "",
        bio=user.bio,
        profile_visibility=user.profile_visibility,
        theme=user.theme,
        has_avatar=user.avatar_path is not None,
    )


def profile_people(session: Session, viewer: User, user_ids: set[int]) -> list[ProfilePerson]:
    if not user_ids:
        return []
    rows = session.scalars(
        select(User).where(User.id.in_(user_ids)).order_by(User.display_name, User.id).limit(50)
    ).all()
    return [
        ProfilePerson(
            public_id=row.public_id,
            username=row.username,
            display_name=row.display_name,
            has_avatar=row.avatar_path is not None and profile_visible(session, viewer, row),
        )
        for row in rows
    ]


def to_profile(session: Session, viewer: User, owner: User) -> ProfileOut:
    visible = profile_visible(session, viewer, owner)
    is_self = viewer.id == owner.id
    sees_friends = is_self or session.get(Friendship, (viewer.id, owner.id)) is not None
    owner_friends = friend_id_set(session, owner.id) if sees_friends else set()
    mutual_ids = owner_friends & friend_id_set(session, viewer.id) if sees_friends and not is_self else set()
    return ProfileOut(
        public_id=owner.public_id,
        username=owner.username,
        display_name=owner.display_name,
        surname=owner.surname or "",
        bio=owner.bio if visible else "",
        has_avatar=visible and owner.avatar_path is not None,
        is_self=is_self,
        relation="self" if is_self else relation_of(session, viewer, owner),
        is_close=session.get(CloseFriend, (viewer.id, owner.id)) is not None,
        friend_count=len(owner_friends) if sees_friends else None,
        mutual_count=len(mutual_ids) if sees_friends and not is_self else None,
        friends=profile_people(session, viewer, owner_friends),
        mutual=profile_people(session, viewer, mutual_ids),
    )


def to_place_out(place: Place) -> PlaceOut:
    return PlaceOut(
        id=place.id, name=place.name, address=place.address, lat=place.lat, lon=place.lon, city=place.city
    )


def like_state(session: Session, viewer_id: int, recommendation_ids: list[int]) -> tuple[set[int], dict[int, int]]:
    if not recommendation_ids:
        return set(), {}
    liked = set(
        session.scalars(
            select(RecommendationLike.recommendation_id).where(
                RecommendationLike.user_id == viewer_id,
                RecommendationLike.recommendation_id.in_(recommendation_ids),
            )
        )
    )
    counts = dict(
        session.execute(
            select(RecommendationLike.recommendation_id, func.count())
            .where(RecommendationLike.recommendation_id.in_(recommendation_ids))
            .group_by(RecommendationLike.recommendation_id)
        ).all()
    )
    return liked, {key: int(value) for key, value in counts.items()}


def photos_by_recommendation(session: Session, recommendation_ids: list[int]) -> dict[int, list[PhotoOut]]:
    grouped: dict[int, list[PhotoOut]] = {recommendation_id: [] for recommendation_id in recommendation_ids}
    if not recommendation_ids:
        return grouped
    rows = session.scalars(
        select(RecommendationPhoto)
        .where(RecommendationPhoto.recommendation_id.in_(recommendation_ids))
        .order_by(RecommendationPhoto.position, RecommendationPhoto.id)
    )
    for row in rows:
        grouped.setdefault(row.recommendation_id, []).append(PhotoOut(id=row.id))
    return grouped


def audience_names(session: Session, viewer_id: int, rows: list[Recommendation]) -> dict[int, list[str]]:
    """Only the author receives the allow or deny list. Other viewers get an empty list."""
    own_ids = [row.id for row in rows if row.author_id == viewer_id and row.visibility in {"allow", "deny"}]
    names: dict[int, list[str]] = {row.id: [] for row in rows}
    if not own_ids:
        return names
    pairs = session.execute(
        select(RecommendationAudience.recommendation_id, User.username)
        .join(User, User.id == RecommendationAudience.user_id)
        .where(RecommendationAudience.recommendation_id.in_(own_ids))
        .order_by(User.username)
    ).all()
    for recommendation_id, username in pairs:
        names.setdefault(recommendation_id, []).append(username)
    return names


def to_recommendation_out(
    rec: Recommendation,
    viewer_id: int,
    liked: bool,
    like_count: int,
    photos: list[PhotoOut],
    audience: list[str],
    on_map: bool,
) -> RecommendationOut:
    return RecommendationOut(
        id=rec.id,
        text=rec.text,
        created_at=rec.created_at,
        author=to_user_out(rec.author),
        place=to_place_out(rec.place),
        is_own=rec.author_id == viewer_id,
        visibility=rec.visibility,
        liked=liked,
        like_count=like_count,
        status=rec.status,
        category=rec.category or "",
        photos=photos,
        audience=audience,
        on_map=on_map,
    )


def recommendation_outs(session: Session, viewer_id: int, rows: list[Recommendation]) -> list[RecommendationOut]:
    ids = [row.id for row in rows]
    liked, counts = like_state(session, viewer_id, ids)
    photos = photos_by_recommendation(session, ids)
    audience = audience_names(session, viewer_id, rows)
    on_map = set()
    if ids:
        on_map = set(
            session.scalars(
                select(Recommendation.id).where(Recommendation.id.in_(ids), recommendation_visible_to(viewer_id))
            ).all()
        )
    return [
        to_recommendation_out(
            row,
            viewer_id,
            row.id in liked,
            counts.get(row.id, 0),
            photos.get(row.id, []),
            audience.get(row.id, []),
            row.id in on_map,
        )
        for row in rows
    ]
