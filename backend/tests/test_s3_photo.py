"""A fresh recommendation photo is stored in the private bucket and read back through the API."""

import base64
import hashlib
import os
from pathlib import Path

import boto3
from fastapi.testclient import TestClient
from moto import mock_aws

from app.config import load_local_env, settings
from app.db import SessionLocal
from app.main import app
from app.models import RecommendationPhoto
from app.seed import DEMO_PASSWORD, reset_and_seed
from app.storage import reset_storage

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
BUCKET = "posledu-photos"


def login(client: TestClient) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"login": "lesha", "password": DEMO_PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_local_env_file_fills_only_unset_variables(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("S3_BUCKET=from-file\nS3_ENDPOINT=http://127.0.0.1:9090\n# comment\n\n", encoding="utf-8")
    monkeypatch.setenv("S3_BUCKET", "already")
    monkeypatch.delenv("S3_ENDPOINT", raising=False)
    load_local_env(env_file)
    assert os.environ["S3_BUCKET"] == "already"
    assert os.environ["S3_ENDPOINT"] == "http://127.0.0.1:9090"


def use_bucket(name: str, value: str) -> None:
    object.__setattr__(settings, name, value)


def test_fresh_photo_roundtrip_uses_the_bucket_key() -> None:
    reset_and_seed()
    previous = {
        "s3_bucket": settings.s3_bucket,
        "s3_region": settings.s3_region,
        "s3_endpoint": settings.s3_endpoint,
        "s3_access_key": settings.s3_access_key,
        "s3_secret_key": settings.s3_secret_key,
    }
    use_bucket("s3_bucket", BUCKET)
    use_bucket("s3_region", "us-east-1")
    use_bucket("s3_endpoint", "")
    use_bucket("s3_access_key", "test-key")
    use_bucket("s3_secret_key", "test-secret")
    try:
        with mock_aws():
            reset_storage()
            client = TestClient(app)
            headers = login(client)
            created = client.post(
                "/api/recommendations",
                json={"name": "Свежее фото", "lat": 55.75, "lon": 37.6, "text": "Проверка S3", "visibility": "friends"},
                headers=headers,
            )
            assert created.status_code == 201, created.text
            recommendation_id = created.json()["id"]
            uploaded = client.post(
                f"/api/recommendations/{recommendation_id}/photos",
                headers=headers,
                files={"file": ("fresh.png", PNG_1X1, "image/png")},
            )
            assert uploaded.status_code == 200, uploaded.text
            photo_id = uploaded.json()["photos"][0]["id"]

            with SessionLocal() as session:
                stored_name = session.get(RecommendationPhoto, photo_id).stored_name
            key = f"recommendations/{stored_name}"
            remote = boto3.client("s3", region_name="us-east-1").get_object(Bucket=BUCKET, Key=key)
            stored = remote["Body"].read()
            downloaded = client.get(
                f"/api/recommendations/{recommendation_id}/photos/{photo_id}",
                headers=headers,
            )

            assert downloaded.status_code == 200, downloaded.text
            assert remote["ContentLength"] == len(PNG_1X1)
            assert hashlib.sha256(stored).digest() == hashlib.sha256(PNG_1X1).digest()
            assert hashlib.sha256(downloaded.content).digest() == hashlib.sha256(PNG_1X1).digest()
            assert not Path(settings.upload_dir, "recommendations", stored_name).is_file()
    finally:
        for name, value in previous.items():
            use_bucket(name, value)
        reset_storage()
