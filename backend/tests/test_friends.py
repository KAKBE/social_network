"""Username search and friend requests. Friendship starts only after acceptance."""

from fastapi.testclient import TestClient

from app.main import app
from app.seed import reset_and_seed

PASSWORD = "Correct-horse1"


def api() -> TestClient:
    return TestClient(app)


def register(client: TestClient, login: str) -> dict[str, str]:
    created = client.post(
        "/api/auth/register",
        json={"login": login, "password": PASSWORD, "display_name": login, "username": login},
    )
    assert created.status_code == 201, created.text
    return {"Authorization": f"Bearer {created.json()['token']}"}


def test_search_and_friend_request_until_accept() -> None:
    reset_and_seed()
    client = api()
    owner = register(client, "friend_owner")
    guest = register(client, "friend_guest")
    client.patch("/api/me", headers=owner, json={"bio": "Только друзьям", "profile_visibility": "friends"})
    owner_id = client.get("/api/me", headers=owner).json()["public_id"]

    found = client.get("/api/users/search", params={"q": "friend_ow"}, headers=guest)
    assert found.status_code == 200
    assert [item["username"] for item in found.json()] == ["friend_owner"]
    assert found.json()[0]["relation"] == "none"
    assert client.get("/api/users/search", params={"q": "friend_"}, headers=owner).json()[0]["username"] == "friend_guest"

    sent = client.post("/api/friend-requests", headers=guest, json={"username": "friend_owner"})
    assert sent.status_code == 201
    request_id = sent.json()["id"]
    assert client.get(f"/api/users/{owner_id}", headers=guest).json()["bio"] == ""
    again = client.post("/api/friend-requests", headers=guest, json={"username": "friend_owner"})
    assert again.status_code == 409
    self_request = client.post("/api/friend-requests", headers=guest, json={"username": "friend_guest"})
    assert self_request.status_code == 409

    incoming = client.get("/api/friend-requests", headers=owner).json()
    assert [item["id"] for item in incoming] == [request_id]
    assert incoming[0]["username"] == "friend_guest"

    rejected = client.post(f"/api/friend-requests/{request_id}/reject", headers=guest)
    assert rejected.status_code == 403
    assert client.post(f"/api/friend-requests/{request_id}/reject", headers=owner).status_code == 204
    assert client.get(f"/api/users/{owner_id}", headers=guest).json()["bio"] == ""

    sent = client.post("/api/friend-requests", headers=guest, json={"username": "friend_owner"})
    request_id = sent.json()["id"]
    assert client.post(f"/api/friend-requests/{request_id}/accept", headers=owner).status_code == 204
    assert client.get(f"/api/users/{owner_id}", headers=guest).json()["bio"] == "Только друзьям"
    assert client.get("/api/users/search", params={"q": "friend_owner"}, headers=guest).json()[0]["relation"] == "friend"


def rename(client: TestClient, headers: dict[str, str], display_name: str, surname: str) -> None:
    updated = client.patch("/api/me", headers=headers, json={"display_name": display_name, "surname": surname})
    assert updated.status_code == 200, updated.text


def test_search_matches_name_and_surname_and_lists_namesakes() -> None:
    reset_and_seed()
    client = api()
    seeker = register(client, "seeker_name")
    first = register(client, "marfa_a")
    second = register(client, "marfa_b")
    rename(client, seeker, "Марфа", "Волкова")
    rename(client, first, "Марфа", "Яхонтова")
    rename(client, second, "Марфа", "Репина")

    found = client.get("/api/users/search", params={"q": "Марфа"}, headers=seeker)
    assert found.status_code == 200
    people = found.json()
    assert [item["username"] for item in people] == ["marfa_a", "marfa_b"]
    assert people[0]["display_name"] == "Марфа"
    assert people[0]["surname"] == "Яхонтова"
    assert "seeker_name" not in [item["username"] for item in people]

    folded = client.get("/api/users/search", params={"q": "марфа"}, headers=seeker)
    assert [item["username"] for item in folded.json()] == ["marfa_a", "marfa_b"]
    upper = client.get("/api/users/search", params={"q": "МАРФА"}, headers=seeker)
    assert [item["username"] for item in upper.json()] == ["marfa_a", "marfa_b"]
    name_prefix = client.get("/api/users/search", params={"q": "Марф"}, headers=seeker)
    assert [item["username"] for item in name_prefix.json()] == ["marfa_a", "marfa_b"]

    by_surname = client.get("/api/users/search", params={"q": "Яхонтова"}, headers=seeker)
    assert [item["username"] for item in by_surname.json()] == ["marfa_a"]
    prefix = client.get("/api/users/search", params={"q": "Яхонт"}, headers=seeker)
    assert [item["username"] for item in prefix.json()] == ["marfa_a"]

    by_login = client.get("/api/users/search", params={"q": "@marfa_a"}, headers=seeker)
    assert [item["username"] for item in by_login.json()] == ["marfa_a"]
    login_prefix = client.get("/api/users/search", params={"q": "@marf"}, headers=seeker)
    assert [item["username"] for item in login_prefix.json()] == ["marfa_a", "marfa_b"]

    wildcard = client.get("/api/users/search", params={"q": "%"}, headers=seeker)
    assert wildcard.status_code == 200
    assert wildcard.json() == []
    underscore = client.get("/api/users/search", params={"q": "_"}, headers=seeker)
    assert underscore.status_code == 200
    assert "marfa_a" in [item["username"] for item in underscore.json()]
    assert all(
        "_" in item["username"] or "_" in item["display_name"] or "_" in (item["surname"] or "")
        for item in underscore.json()
    )

    broken = client.get("/api/users/search", params={"q": "<"}, headers=seeker)
    assert broken.status_code == 422
    assert broken.json()["detail"] == "Некорректный запрос"
