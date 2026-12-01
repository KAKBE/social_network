"""Demo places stay distinct: at most three different comments, and neighbors sit apart."""

import hashlib
import math
import random

from app.seed import (
    CIRCLE,
    FRIENDS,
    NETWORK,
    PHOTO_ROOT,
    STRANGERS,
    assign_posts,
    author_post_counts,
    demo_friendships,
)
from app.seed_venues import NEIGHBORHOODS, VENUES


def meters(left: dict, right: dict) -> float:
    lat = math.radians((left["lat"] + right["lat"]) / 2)
    dy = (left["lat"] - right["lat"]) * 111_320
    dx = (left["lon"] - right["lon"]) * 111_320 * math.cos(lat)
    return math.hypot(dx, dy)


def test_venues_have_at_most_three_different_comments() -> None:
    names = [venue["name"] for venue in VENUES]
    assert len(names) == len(set(names))
    coordinates = [(round(venue["lat"], 5), round(venue["lon"], 5)) for venue in VENUES]
    assert len(coordinates) == len(set(coordinates))
    for venue in VENUES:
        assert 1 <= len(venue["texts"]) <= 3
        assert len(set(venue["texts"])) == len(venue["texts"])
        assert len(venue["photos"]) == len(venue["texts"])
        assert len(set(venue["photos"])) == len(venue["photos"])
        hashes = {hashlib.sha256((PHOTO_ROOT / name).read_bytes()).digest() for name in venue["photos"]}
        assert len(hashes) == len(venue["photos"])
        for name in venue["photos"]:
            assert (PHOTO_ROOT / name).is_file()

    counts = author_post_counts()
    assert sum(counts[: 1 + len(FRIENDS)]) <= 200
    plan = assign_posts(counts, VENUES, random.Random(42))
    assert len(plan) == 1 + len(FRIENDS) + len(STRANGERS) + len(CIRCLE) + len(NETWORK)
    used: dict[int, set[int]] = {}
    for slots, count in zip(plan, counts, strict=True):
        assert len(slots) == count
        for venue_index, text_index in slots:
            used.setdefault(venue_index, set()).add(text_index)
    assert all(len(texts) <= 3 for texts in used.values())
    assert len(used) == len(VENUES)


def test_walking_streets_have_neighboring_places() -> None:
    by_name = {venue["name"]: venue for venue in VENUES}
    assert len(NEIGHBORHOODS) >= 8
    for names in NEIGHBORHOODS:
        places = [by_name[name] for name in names]
        distances = [
            meters(places[left], places[right])
            for left in range(len(places))
            for right in range(left + 1, len(places))
        ]
        assert min(distances) >= 15
        assert min(distances) <= 180
        assert max(distances) <= 1000


def test_demo_has_a_wide_friend_graph() -> None:
    pairs = demo_friendships()
    friends_of: dict[str, set[str]] = {}
    for left, right in pairs:
        friends_of.setdefault(left, set()).add(right)
        friends_of.setdefault(right, set()).add(left)
    assert "sasha" not in friends_of["anya"]
    assert "anya" not in friends_of["sasha"]
    assert "lesha" not in friends_of["stranger1"]
    assert "anya" in friends_of["stranger1"]
    assert friends_of["lesha"] == {username for username, *_rest in FRIENDS}
    assert len(FRIENDS) + len(STRANGERS) + len(CIRCLE) + len(NETWORK) >= 40
    for username, *_rest in NETWORK:
        assert "lesha" not in friends_of[username]
        assert len(friends_of[username]) >= 2
