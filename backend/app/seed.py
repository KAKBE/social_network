"""Brings the schema to the latest migration, clears user data and loads the demo.

Places are real Moscow venues. One place has at most three comments, and the
comments differ. Landmark photographs are credited in app/seed_photos/SOURCES.txt.
Logins of the demo accounts stay stable because the tests and the trial script
sign in with them.
"""

import random
import secrets
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.migrations import upgrade_to_head
from app.models import (
    Friendship,
    GeocodeCacheEntry,
    PerfSample,
    Place,
    PlaceList,
    Recommendation,
    RecommendationPhoto,
    User,
)
from app.security import hash_password
from app.seed_venues import VENUES

DEMO_PASSWORD = "demo1234"
# login, display name, surname, bio
MAIN_USER = ("lesha", "Лёша", "Волков", "Собираю места, куда можно пойти после пар.")
FRIENDS = [
    ("anya", "Аня", "Соколова", "Люблю тихие залы и кофе рядом."),
    ("sasha", "Саша", "Орлов", "Чаще зову гулять, чем сидеть дома."),
    ("kristina", "Кристина", "Белова", "Ищу места, где можно долго разговаривать."),
    ("dima", "Дима", "Кузнецов", "Хожу на выставки и в библиотеки."),
    ("masha", "Маша", "Лебедева", "Собираю дворы и парки в центре."),
    ("ira", "Ира", "Морозова", "Люблю короткие прогулки после пар."),
    ("kostya", "Костя", "Фролов", "Ищу места, где можно поесть и не спешить."),
    ("lena", "Лена", "Крылова", "Хожу в музеи по одному залу за раз."),
    ("timur", "Тимур", "Сафин", "Зову друзей туда, где можно посидеть на улице."),
    ("nina", "Нина", "Орлова", "Записываю, где нормальный завтрак и есть розетка."),
    ("gleb", "Глеб", "Морозов", "Хожу пешком и захожу в первую открытую дверь."),
    ("vera", "Вера", "Ильина", "Люблю короткие выставки и длинный чай после них."),
    ("artur", "Артур", "Седов", "Ищу места, где можно говорить не шёпотом."),
    ("yana", "Яна", "Фомина", "Собираю кофейни, в которых не торопят."),
    ("roman", "Роман", "Гусев", "Чаще зову на набережную, чем в ресторан."),
    ("alina", "Алина", "Берестова", "Хожу в библиотеки и в ближайшую к ним булочную."),
    ("kirill", "Кирилл", "Лапин", "Отмечаю дворы, где можно посидеть после пар."),
]
STRANGERS = [
    ("stranger1", "Никита", "Егоров", "Друг Ани, с Лёшей не знаком."),
    ("stranger2", "Оля", "Смирнова", "Ходит по тем же местам, но в другой компании."),
    ("stranger3", "Паша", "Новиков", "Редко бывает в центре, зато советует точно."),
]
# Friends of Lesha's friends. They are not friends with Lesha, so their posts stay off his map.
CIRCLE = [
    ("vika", "Вика", "Павлова", "Чаще гуляю с Аней, чем сижу дома."),
    ("polina", "Полина", "Чернова", "Собираю тихие дворы и кофейни."),
    ("egor", "Егор", "Мишин", "Хожу на выставки после работы."),
    ("sofia", "Софья", "Громова", "Люблю парки, где можно долго разговаривать."),
]
# Not friends with Lesha. Their posts stay off his map, but they know his friends.
NETWORK = [
    ("marina", "Марина", "Волкова", "Дружу с Аней и хожу по тем же кофейням."),
    ("oleg", "Олег", "Белов", "Зову компанию туда, где можно сидеть на улице."),
    ("dasha", "Даша", "Крылова", "Ищу тихие залы рядом с шумными улицами."),
    ("ilya", "Илья", "Соколов", "Хожу на выставки по одному залу."),
    ("tanya", "Таня", "Лебедева", "После музея всегда ищу суп, а не десерт."),
    ("boris", "Борис", "Фролов", "Собираю места, где не включают громкую музыку."),
    ("zoya", "Зоя", "Орлова", "Гуляю длинными маршрутами и редко сижу внутри."),
    ("mark", "Марк", "Сафин", "Отмечаю дворы, в которые можно свернуть с Арбата."),
    ("liza", "Лиза", "Седова", "Люблю библиотеки больше, чем кофейни с ноутбуками."),
    ("pavel", "Павел", "Гусев", "Ищу обед, после которого ещё хочется идти пешком."),
    ("sveta", "Света", "Фомина", "Хожу на Пятницкую и записываю, где не было очереди."),
    ("denis", "Денис", "Лапин", "Зову друзей в места, которые нашёл случайно."),
    ("nadya", "Надя", "Павлова", "Чаще сижу с Полиной, чем с большой компанией."),
    ("ruslan", "Руслан", "Ильин", "Хожу по «Флакону» и редко выхожу в центр."),
    ("mila", "Мила", "Берестова", "Собираю чайные, где можно просидеть до закрытия."),
    ("anton", "Антон", "Егоров", "Друг Никиты. С Лёшей не знаком и не стремится."),
]
RECOMMENDATIONS_PER_FRIEND = 10
POSTS_PER_OTHER = 3
RECOMMENDATIONS_PER_STRANGER = POSTS_PER_OTHER
PUBLIC_PER_USER = 4
PHOTO_ROOT = Path(__file__).resolve().parent / "seed_photos"
AVATAR_ROOT = PHOTO_ROOT / "avatars"


def add_user(session: Session, username: str, display_name: str, surname: str, bio: str, password_hash: str) -> User:
    user = User(
        login=username,
        username=username,
        display_name=display_name,
        surname=surname,
        bio=bio,
        password_hash=password_hash,
    )
    session.add(user)
    session.flush()
    avatar = AVATAR_ROOT / f"{username}.jpg"
    if avatar.is_file():
        stored_name = f"{secrets.token_hex(16)}.jpg"
        (avatar_directory() / stored_name).write_bytes(avatar.read_bytes())
        user.avatar_path = stored_name
    return user


def befriend(session: Session, a: User, b: User) -> None:
    session.add_all([Friendship(user_id=a.id, friend_id=b.id), Friendship(user_id=b.id, friend_id=a.id)])


def upload_directory(kind: str) -> Path:
    path = Path(settings.upload_dir) / kind
    path.mkdir(parents=True, exist_ok=True)
    return path


def avatar_directory() -> Path:
    return upload_directory("avatars")


def photo_directory() -> Path:
    return upload_directory("recommendations")


def clear_seed_photos() -> None:
    for kind in ("recommendations", "avatars"):
        directory = Path(settings.upload_dir) / kind
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=True, exist_ok=True)


def author_post_counts() -> list[int]:
    visible = 1 + len(FRIENDS)
    others = len(STRANGERS) + len(CIRCLE) + len(NETWORK)
    return [RECOMMENDATIONS_PER_FRIEND] * visible + [POSTS_PER_OTHER] * others


def demo_friendships() -> list[tuple[str, str]]:
    """Undirected pairs. Anya and Sasha stay unconnected: a test depends on that."""
    seen: set[tuple[str, str]] = set()
    pairs: list[tuple[str, str]] = []

    def add(left: str, right: str) -> None:
        if left == right or {left, right} == {"anya", "sasha"}:
            raise ValueError(f"такая дружба не нужна: {left} {right}")
        key = tuple(sorted((left, right)))
        if key in seen:
            return
        seen.add(key)
        pairs.append((left, right))

    for username, *_rest in FRIENDS:
        add("lesha", username)
    for left, right in (("ira", "lena"), ("kostya", "timur"), ("ira", "kostya"), ("lena", "timur")):
        add(left, right)
    add("stranger1", "anya")
    add("stranger2", "sasha")
    add("stranger3", "kristina")
    add("stranger1", "stranger2")
    add("stranger1", "stranger3")
    add("stranger2", "stranger3")
    add("vika", "anya")
    add("vika", "stranger1")
    add("vika", "ira")
    add("polina", "sasha")
    add("polina", "kristina")
    add("polina", "kostya")
    add("egor", "dima")
    add("egor", "stranger3")
    add("egor", "timur")
    add("sofia", "masha")
    add("sofia", "stranger2")
    add("sofia", "lena")
    add("vika", "polina")
    add("egor", "sofia")
    add("polina", "egor")
    clusters = (
        ("anya", "nina", "kristina", "vika", "marina", "oleg", "dasha"),
        ("sasha", "masha", "timur", "sofia", "roman", "zoya", "mark"),
        ("dima", "lena", "egor", "kirill", "ilya", "tanya"),
        ("kostya", "ira", "yana", "pavel", "sveta", "denis"),
        ("gleb", "vera", "artur", "alina", "boris", "liza"),
        ("stranger1", "polina", "nadya", "ruslan", "mila", "anton"),
    )
    for cluster in clusters:
        for index, username in enumerate(cluster):
            add(username, cluster[(index + 1) % len(cluster)])
            add(username, cluster[(index + 2) % len(cluster)])
    for left, right in (
        ("marina", "ilya"),
        ("dasha", "zoya"),
        ("pavel", "boris"),
        ("sveta", "tanya"),
        ("oleg", "ruslan"),
        ("mark", "liza"),
        ("denis", "anton"),
        ("nadya", "kristina"),
        ("mila", "vera"),
        ("anton", "stranger3"),
        ("boris", "kostya"),
        ("liza", "alina"),
    ):
        add(left, right)
    return pairs


def post_assignments(
    author_count: int, per_author: int, venues: list[dict], rng: random.Random
) -> list[list[tuple[int, int]]]:
    return assign_posts([per_author] * author_count, venues, rng)


def assign_posts(counts: list[int], venues: list[dict], rng: random.Random) -> list[list[tuple[int, int]]]:
    """Hand out (venue, text) pairs. A venue is used once before any venue is used twice."""
    if any(len(venue["texts"]) > 3 or len(venue["photos"]) != len(venue["texts"]) for venue in venues):
        raise ValueError("у места не больше трёх разных отзывов и столько же фото")
    if any(len(set(venue["texts"])) != len(venue["texts"]) for venue in venues):
        raise ValueError("отзывы одного места должны отличаться")
    if any(len(set(venue["photos"])) != len(venue["photos"]) for venue in venues):
        raise ValueError("фотографии одного места должны отличаться")
    needed = sum(counts)
    first = [(index, 0) for index in range(len(venues))]
    extra = [
        (index, text_index)
        for index, venue in enumerate(venues)
        for text_index in range(1, len(venue["texts"]))
    ]
    rng.shuffle(first)
    rng.shuffle(extra)
    slots = first + extra
    if len(slots) < needed:
        raise ValueError("не хватает мест для демо")
    chosen = slots[:needed]
    rng.shuffle(chosen)
    chunks = []
    cursor = 0
    for count in counts:
        chunks.append(chosen[cursor : cursor + count])
        cursor += count
    return chunks


def add_recommendations(
    session: Session, rng: random.Random, author: User, slots: list[tuple[int, int]]
) -> None:
    now = datetime.now(UTC)
    directory = photo_directory()
    for offset, (venue_index, text_index) in enumerate(slots):
        venue = VENUES[venue_index]
        place = Place(
            name=venue["name"],
            address=venue["address"],
            lat=venue["lat"],
            lon=venue["lon"],
            created_by=author.id,
            city="Москва",
        )
        session.add(place)
        session.flush()
        # The newest posts are visible to anyone who opens the profile.
        # Older ones stay with friends, so the map of a stranger stays empty.
        if offset < PUBLIC_PER_USER:
            created_at = now - timedelta(days=offset, hours=rng.randint(1, 12))
            visibility = "everyone"
        else:
            created_at = now - timedelta(days=7 + offset, hours=rng.randint(1, 12))
            visibility = "friends"
        recommendation = Recommendation(
            author_id=author.id,
            place_id=place.id,
            text=venue["texts"][text_index],
            category=venue["category"],
            visibility=visibility,
            created_at=created_at,
        )
        session.add(recommendation)
        session.flush()
        stored_name = f"{secrets.token_hex(16)}.jpg"
        photo_name = venue["photos"][text_index]
        (directory / stored_name).write_bytes((PHOTO_ROOT / photo_name).read_bytes())
        session.add(RecommendationPhoto(recommendation_id=recommendation.id, stored_name=stored_name, position=0))


def seed(session: Session) -> None:
    clear_seed_photos()
    rng = random.Random(42)
    password_hash = hash_password(DEMO_PASSWORD)
    main = add_user(session, *MAIN_USER, password_hash)
    friends = [add_user(session, *row, password_hash) for row in FRIENDS]
    strangers = [add_user(session, *row, password_hash) for row in STRANGERS]
    circle = [add_user(session, *row, password_hash) for row in CIRCLE]

    network = [add_user(session, *row, password_hash) for row in NETWORK]
    # Anya and Sasha stay unconnected. stranger1 stays a friend of Anya, not of Lesha.
    by_name = {user.username: user for user in (main, *friends, *strangers, *circle, *network)}
    for left, right in demo_friendships():
        befriend(session, by_name[left], by_name[right])

    authors = [main, *friends, *strangers, *circle, *network]
    plan = assign_posts(author_post_counts(), VENUES, rng)
    for author, slots in zip(authors, plan, strict=True):
        add_recommendations(session, rng, author, slots)

    session.add(PlaceList(owner_id=main.id, title="Учёба"))
    session.commit()


def reset_and_seed() -> None:
    # Measurements and the geocoder cache are evidence for the RAT and survive a data reset.
    kept = {PerfSample.__tablename__, GeocodeCacheEntry.__tablename__}
    upgrade_to_head()
    cleared = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name not in kept)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {cleared} RESTART IDENTITY CASCADE"))
    with SessionLocal() as session:
        seed(session)


if __name__ == "__main__":
    reset_and_seed()
    print(
        f"Готово: {MAIN_USER[0]}, друзей {len(FRIENDS)}, ещё {len(STRANGERS) + len(CIRCLE) + len(NETWORK)}. "
        f"У друзей Лёши по {RECOMMENDATIONS_PER_FRIEND} постов, у остальных по {POSTS_PER_OTHER}. "
        f"Пароль: {DEMO_PASSWORD}"
    )
