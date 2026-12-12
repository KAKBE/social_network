"""Photo storage: a private disk folder, or an S3 bucket selected by configuration."""

from pathlib import Path

import pytest
from fastapi import HTTPException

from app.api.files import read_named
from app.storage import (
    DiskStorage,
    S3ObjectStorage,
    StorageNotFound,
    StorageUnavailable,
    copy_prefix,
    disk_storage,
    ensure_bucket,
    media_type_for,
    object_key,
    select_storage,
)

PNG = b"\x89PNG\r\n\x1a\nfake"


def test_disk_storage_writes_reads_and_deletes_under_its_folder(tmp_path: Path) -> None:
    store = disk_storage(tmp_path)
    store.put(object_key("avatars", "face.png"), PNG, "image/png")
    stored = tmp_path / "avatars" / "face.png"
    assert stored.read_bytes() == PNG
    assert store.get(object_key("avatars", "face.png")) == (PNG, "image/png")
    store.delete(object_key("avatars", "face.png"))
    assert not stored.exists()
    store.delete(object_key("avatars", "face.png"))


def test_disk_storage_rejects_names_that_leave_the_folder(tmp_path: Path) -> None:
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    for name in ("../secret.txt", "..\\secret.txt", "nested/face.png", "", ".", ".."):
        with pytest.raises(StorageNotFound):
            object_key("avatars", name)
    assert outside.read_text(encoding="utf-8") == "secret"


def test_missing_object_is_not_found(tmp_path: Path) -> None:
    store = disk_storage(tmp_path)
    with pytest.raises(StorageNotFound):
        store.get(object_key("recommendations", "missing.jpg"))


def test_clear_removes_one_folder_and_leaves_the_other(tmp_path: Path) -> None:
    store = disk_storage(tmp_path)
    store.put(object_key("avatars", "a.jpg"), b"a", "image/jpeg")
    store.put(object_key("recommendations", "b.jpg"), b"b", "image/jpeg")
    store.clear("avatars")
    assert not (tmp_path / "avatars" / "a.jpg").exists()
    assert store.get(object_key("recommendations", "b.jpg"))[0] == b"b"


def test_media_type_follows_the_stored_suffix() -> None:
    assert media_type_for("a.png") == "image/png"
    assert media_type_for("a.webp") == "image/webp"
    assert media_type_for("a.jpg") == "image/jpeg"
    assert media_type_for("a.jpeg") == "image/jpeg"


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.fail_put = False

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        if self.fail_put:
            raise FakeClientError("InternalError")
        self.objects[(Bucket, Key)] = (Body, ContentType)

    def get_object(self, *, Bucket: str, Key: str) -> dict:
        try:
            body, content_type = self.objects[(Bucket, Key)]
        except KeyError:
            raise FakeClientError("NoSuchKey") from None
        return {"Body": FakeBody(body), "ContentType": content_type}

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)

    def list_objects_v2(self, *, Bucket: str, Prefix: str, ContinuationToken: str | None = None) -> dict:
        keys = [key for bucket, key in self.objects if bucket == Bucket and key.startswith(Prefix)]
        return {"Contents": [{"Key": key} for key in keys], "IsTruncated": False}


class FakeBody:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def read(self) -> bytes:
        return self.data


class FakeClientError(Exception):
    def __init__(self, code: str) -> None:
        self.response = {"Error": {"Code": code}}


def test_s3_storage_uses_the_bucket_and_keeps_the_content_type() -> None:
    client = FakeS3()
    store = S3ObjectStorage(client, "posledu")
    store.put("recommendations/place.jpg", b"jpeg", "image/jpeg")
    assert client.objects[("posledu", "recommendations/place.jpg")] == (b"jpeg", "image/jpeg")
    assert store.get("recommendations/place.jpg") == (b"jpeg", "image/jpeg")
    store.delete("recommendations/place.jpg")
    assert ("posledu", "recommendations/place.jpg") not in client.objects
    with pytest.raises(StorageNotFound):
        store.get("recommendations/place.jpg")


def test_s3_put_failure_is_reported_as_unavailable() -> None:
    client = FakeS3()
    client.fail_put = True
    store = S3ObjectStorage(client, "posledu")
    with pytest.raises(StorageUnavailable):
        store.put("avatars/a.jpg", b"a", "image/jpeg")


def test_missing_photo_and_storage_outage_become_http_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.api.files.get_storage", lambda: disk_storage(tmp_path))
    with pytest.raises(HTTPException) as missing:
        read_named("avatars", "missing.png")
    assert missing.value.status_code == 404

    class Down:
        def get(self, key: str) -> tuple[bytes, str]:
            raise StorageUnavailable(key)

    monkeypatch.setattr("app.api.files.get_storage", lambda: Down())
    with pytest.raises(HTTPException) as outage:
        read_named("avatars", "a.png")
    assert outage.value.status_code == 503
    assert outage.value.detail == "Хранилище фотографий недоступно"


def test_disk_io_error_and_missing_bucket_are_outages(tmp_path: Path) -> None:
    blocked = tmp_path / "avatars"
    blocked.write_text("not a directory", encoding="utf-8")
    with pytest.raises(StorageUnavailable):
        disk_storage(tmp_path).put(object_key("avatars", "a.jpg"), b"a", "image/jpeg")

    class MissingBucket:
        def get_object(self, **kwargs: object) -> dict:
            raise FakeClientError("NoSuchBucket")

    with pytest.raises(StorageUnavailable):
        S3ObjectStorage(MissingBucket(), "posledu").get("avatars/a.jpg")


def test_existing_bucket_without_create_permission_is_left_alone() -> None:
    class Denied:
        def head_bucket(self, **kwargs: object) -> None:
            raise FakeClientError("AccessDenied")

        def create_bucket(self, **kwargs: object) -> None:
            raise AssertionError("бакет уже есть, создавать его не нужно")

    ensure_bucket(Denied(), "posledu", "eu-central-1")


def test_empty_bucket_name_keeps_files_on_disk(tmp_path: Path) -> None:
    store = select_storage("", tmp_path)
    assert isinstance(store, DiskStorage)


def test_copy_prefix_uploads_only_missing_files(tmp_path: Path) -> None:
    import boto3
    from moto import mock_aws

    disk = disk_storage(tmp_path)
    disk.put(object_key("avatars", "keep.jpg"), b"old", "image/jpeg")
    disk.put(object_key("avatars", "new.jpg"), b"new", "image/jpeg")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        ensure_bucket(client, "posledu", "us-east-1")
        remote = S3ObjectStorage(client, "posledu")
        remote.put("avatars/keep.jpg", b"already", "image/jpeg")
        assert copy_prefix(disk, remote, "avatars") == 1
        assert remote.get("avatars/keep.jpg")[0] == b"already"
        assert remote.get("avatars/new.jpg")[0] == b"new"
        assert copy_prefix(disk, remote, "recommendations") == 0


def test_boto3_roundtrip_against_a_private_bucket() -> None:
    import boto3
    from moto import mock_aws

    with mock_aws():
        client = boto3.client("s3", region_name="eu-central-1")
        ensure_bucket(client, "posledu", "eu-central-1")
        ensure_bucket(client, "posledu", "eu-central-1")
        store = S3ObjectStorage(client, "posledu")
        store.put("avatars/a.jpg", b"face", "image/jpeg")
        assert store.get("avatars/a.jpg") == (b"face", "image/jpeg")
        store.put("recommendations/b.jpg", b"place", "image/jpeg")
        store.clear("recommendations")
        assert store.get("avatars/a.jpg")[0] == b"face"
        with pytest.raises(StorageNotFound):
            store.get("recommendations/b.jpg")
        response = client.get_object(Bucket="posledu", Key="avatars/a.jpg")
        assert response["Body"].read() == b"face"


def test_s3_clear_deletes_only_the_chosen_prefix() -> None:
    client = FakeS3()
    store = S3ObjectStorage(client, "posledu")
    store.put("avatars/a.jpg", b"a", "image/jpeg")
    store.put("recommendations/b.jpg", b"b", "image/jpeg")
    store.clear("avatars/")
    assert ("posledu", "recommendations/b.jpg") in client.objects
    assert ("posledu", "avatars/a.jpg") not in client.objects
