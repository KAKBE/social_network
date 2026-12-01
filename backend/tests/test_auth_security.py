"""Session lifetime, server-side logout, failed login limit and the local-only perf export."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import login_limit
from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import AuthSession, utcnow
from app.seed import DEMO_PASSWORD, reset_and_seed

NEW_PASSWORD = "Correct-horse1"


def log_in(client: TestClient, login: str = "lesha", password: str = DEMO_PASSWORD) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"login": login, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_logout_ends_the_session_on_the_server() -> None:
    reset_and_seed()
    client = TestClient(app)
    headers = log_in(client)
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    after = client.get("/api/me", headers=headers)
    assert after.status_code == 401
    assert client.post("/api/auth/logout", headers=headers).status_code == 401


def test_old_session_expires_and_is_removed() -> None:
    reset_and_seed()
    client = TestClient(app)
    headers = log_in(client)
    token = headers["Authorization"].removeprefix("Bearer ")
    with SessionLocal() as session:
        auth = session.get(AuthSession, token)
        auth.created_at = utcnow() - timedelta(days=settings.session_ttl_days, minutes=1)
        session.commit()
    expired = client.get("/api/me", headers=headers)
    assert expired.status_code == 401
    assert expired.json()["detail"] == "Сессия истекла, войдите снова"
    with SessionLocal() as session:
        assert session.get(AuthSession, token) is None


def test_password_change_ends_other_sessions() -> None:
    reset_and_seed()
    client = TestClient(app)
    phone = log_in(client)
    laptop = log_in(client)
    changed = client.post(
        "/api/me/password",
        json={"current_password": DEMO_PASSWORD, "password": NEW_PASSWORD, "password_repeat": NEW_PASSWORD},
        headers=laptop,
    )
    assert changed.status_code == 204, changed.text
    assert client.get("/api/me", headers=phone).status_code == 401
    assert client.get("/api/me", headers=laptop).status_code == 200
    reset_and_seed()


def test_repeated_wrong_passwords_are_slowed_down() -> None:
    reset_and_seed()
    client = TestClient(app)
    for _ in range(login_limit.MAX_FAILURES):
        wrong = client.post("/api/auth/login", json={"login": "lesha", "password": "wrong"})
        assert wrong.status_code == 401
    blocked = client.post("/api/auth/login", json={"login": "LESHA", "password": DEMO_PASSWORD})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    assert "Попробуйте через" in blocked.json()["detail"]
    other = TestClient(app, client=("10.0.0.7", 50000))
    log_in(other)
    log_in(client, "anya")


def test_unknown_login_counts_as_a_failure_and_success_clears_the_count() -> None:
    reset_and_seed()
    client = TestClient(app)
    for _ in range(login_limit.MAX_FAILURES):
        response = client.post("/api/auth/login", json={"login": "nobody_here", "password": "wrong"})
        assert response.status_code == 401
    assert client.post("/api/auth/login", json={"login": "nobody_here", "password": "x"}).status_code == 429

    for _ in range(login_limit.MAX_FAILURES - 1):
        client.post("/api/auth/login", json={"login": "anya", "password": "wrong"})
    log_in(client, "anya")
    for _ in range(login_limit.MAX_FAILURES - 1):
        client.post("/api/auth/login", json={"login": "anya", "password": "wrong"})
    log_in(client, "anya")


def test_failures_expire_after_the_window() -> None:
    for step in range(login_limit.MAX_FAILURES):
        assert login_limit.reserve("1.2.3.4", "lesha", now=100.0 + step) == 0
    assert login_limit.reserve("1.2.3.4", "lesha", now=105.0) == login_limit.WINDOW_S - 5
    assert login_limit.reserve("1.2.3.4", "lesha", now=100.0 + login_limit.WINDOW_S) == 0


def test_parallel_attempts_cannot_pass_the_limit_together() -> None:
    with ThreadPoolExecutor(max_workers=20) as pool:
        waits = list(pool.map(lambda _: login_limit.reserve("1.2.3.4", "anya"), range(40)))
    assert waits.count(0) == login_limit.MAX_FAILURES


def test_perf_export_is_only_served_to_this_computer() -> None:
    assert TestClient(app, client=("192.168.1.20", 50000)).get("/api/perf.csv").status_code == 403
    local = TestClient(app, client=("127.0.0.1", 50000))
    allowed = local.get("/api/perf.csv")
    assert allowed.status_code == 200
    assert allowed.text.startswith("series,seq,")
    proxied_phone = local.get("/api/perf.csv", headers={"X-Forwarded-For": "127.0.0.1, 192.168.1.20"})
    assert proxied_phone.status_code == 403
    proxied_local = local.get("/api/perf.csv", headers={"X-Forwarded-For": "::1"})
    assert proxied_local.status_code == 200
    dual_stack = local.get("/api/perf.csv", headers={"X-Forwarded-For": "::ffff:127.0.0.1"})
    assert dual_stack.status_code == 200
    mapped_phone = local.get("/api/perf.csv", headers={"X-Forwarded-For": "::ffff:192.168.1.20"})
    assert mapped_phone.status_code == 403


def test_sessions_of_a_user_are_not_shared_across_users() -> None:
    reset_and_seed()
    client = TestClient(app)
    lesha = log_in(client)
    anya = log_in(client, "anya")
    client.post("/api/auth/logout", headers=lesha)
    assert client.get("/api/me", headers=anya).status_code == 200
    with SessionLocal() as session:
        tokens = session.scalars(select(AuthSession.token)).all()
    assert lesha["Authorization"].removeprefix("Bearer ") not in tokens
