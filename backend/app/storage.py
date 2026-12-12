"""Avatar and recommendation photos.

An empty S3_BUCKET keeps the files in UPLOAD_DIR. A bucket name stores the same
keys in a private S3-compatible bucket. The API still checks who may see a photo
before reading it, so the bucket itself is not public.
"""

import shutil
from pathlib import Path

from app.config import settings

FOLDERS = frozenset({"avatars", "recommendations"})


class StorageNotFound(Exception):
    pass


class StorageUnavailable(Exception):
    pass


def media_type_for(name: str) -> str:
    suffix = Path(name).suffix.lower()
    if suffix == ".png":
        return "image/png"
    if suffix == ".webp":
        return "image/webp"
    return "image/jpeg"


def object_key(folder: str, name: str) -> str:
    if folder not in FOLDERS or not _safe_name(name):
        raise StorageNotFound(name)
    return f"{folder}/{name}"


def _safe_name(name: str) -> bool:
    return bool(name) and name not in {".", ".."} and "/" not in name and "\\" not in name and ".." not in name


class DiskStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        except OSError as exc:
            raise StorageUnavailable(key) from exc

    def get(self, key: str) -> tuple[bytes, str]:
        path = self._path(key)
        if not path.is_file():
            raise StorageNotFound(key)
        try:
            return path.read_bytes(), media_type_for(path.name)
        except OSError as exc:
            raise StorageUnavailable(key) from exc

    def delete(self, key: str) -> None:
        path = self._path(key)
        try:
            if path.is_file():
                path.unlink()
        except OSError as exc:
            raise StorageUnavailable(key) from exc

    def clear(self, prefix: str) -> None:
        folder = prefix.strip("/")
        if folder not in FOLDERS:
            raise StorageNotFound(prefix)
        directory = self.root / folder
        try:
            if directory.exists():
                shutil.rmtree(directory)
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageUnavailable(prefix) from exc

    def _path(self, key: str) -> Path:
        folder, separator, name = key.partition("/")
        if not separator or folder not in FOLDERS or not _safe_name(name):
            raise StorageNotFound(key)
        directory = (self.root / folder).resolve()
        path = (directory / name).resolve()
        if path.parent != directory:
            raise StorageNotFound(key)
        return path


def disk_storage(root: Path) -> DiskStorage:
    return DiskStorage(root)


class S3ObjectStorage:
    def __init__(self, client: object, bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    def put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        except Exception as exc:
            raise StorageUnavailable(key) from exc

    def get(self, key: str) -> tuple[bytes, str]:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            if _error_code(exc) in {"NoSuchKey", "404", "NotFound"}:
                raise StorageNotFound(key) from exc
            raise StorageUnavailable(key) from exc
        body = response["Body"]
        try:
            data = body.read()
        except Exception as exc:
            raise StorageUnavailable(key) from exc
        finally:
            close = getattr(body, "close", None)
            if close is not None:
                close()
        content_type = response.get("ContentType") or media_type_for(key)
        if content_type in {"application/octet-stream", "binary/octet-stream"}:
            content_type = media_type_for(key)
        return data, content_type

    def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise StorageUnavailable(key) from exc

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception as exc:
            if _error_code(exc) in {"NoSuchKey", "404", "NotFound"}:
                return False
            raise StorageUnavailable(key) from exc

    def clear(self, prefix: str) -> None:
        folder = prefix.strip("/")
        if folder not in FOLDERS:
            raise StorageNotFound(prefix)
        prefix = f"{folder}/"
        token = None
        while True:
            kwargs: dict[str, str] = {"Bucket": self.bucket, "Prefix": prefix}
            if token:
                kwargs["ContinuationToken"] = token
            try:
                page = self.client.list_objects_v2(**kwargs)
            except Exception as exc:
                raise StorageUnavailable(prefix) from exc
            for item in page.get("Contents") or []:
                self.delete(item["Key"])
            if not page.get("IsTruncated"):
                return
            token = page.get("NextContinuationToken")


def copy_prefix(source: DiskStorage, destination: S3ObjectStorage, folder: str) -> int:
    """Copy one local folder into the bucket. An object that already exists is left as it is."""
    if folder not in FOLDERS:
        raise StorageNotFound(folder)
    directory = source.root / folder
    if not directory.is_dir():
        return 0
    copied = 0
    for path in sorted(directory.iterdir()):
        if not path.is_file():
            continue
        key = object_key(folder, path.name)
        if destination.exists(key):
            continue
        destination.put(key, path.read_bytes(), media_type_for(path.name))
        copied += 1
    return copied


def select_storage(bucket: str, upload_dir: Path, client: object | None = None) -> DiskStorage | S3ObjectStorage:
    if bucket:
        if client is None:
            raise StorageUnavailable(bucket)
        return S3ObjectStorage(client, bucket)
    return disk_storage(upload_dir)


def _error_code(exc: Exception) -> str:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        return str(response.get("Error", {}).get("Code", ""))
    return ""


def s3_client():
    if not settings.s3_access_key or not settings.s3_secret_key:
        raise StorageUnavailable("S3_ACCESS_KEY and S3_SECRET_KEY are required when S3_BUCKET is set")
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint or None,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region or "us-east-1",
        config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
    )


def ensure_bucket(client: object, bucket: str, region: str) -> None:
    try:
        client.head_bucket(Bucket=bucket)
        return
    except Exception as exc:
        code = _error_code(exc)
        if code in {"403", "AccessDenied", "Forbidden"}:
            return
        if code not in {"404", "NoSuchBucket", "NotFound"}:
            raise StorageUnavailable(bucket) from exc
    try:
        if region == "us-east-1":
            client.create_bucket(Bucket=bucket)
        else:
            client.create_bucket(
                Bucket=bucket,
                CreateBucketConfiguration={"LocationConstraint": region},
            )
    except Exception as exc:
        raise StorageUnavailable(bucket) from exc


_storage: DiskStorage | S3ObjectStorage | None = None


def get_storage() -> DiskStorage | S3ObjectStorage:
    global _storage
    if _storage is None:
        if settings.s3_bucket:
            client = s3_client()
            ensure_bucket(client, settings.s3_bucket, settings.s3_region or "us-east-1")
            _storage = S3ObjectStorage(client, settings.s3_bucket)
        else:
            _storage = select_storage("", Path(settings.upload_dir))
    return _storage


def reset_storage() -> None:
    global _storage
    _storage = None


def main() -> None:
    if not settings.s3_bucket:
        raise SystemExit("Задайте S3_BUCKET, S3_ACCESS_KEY и S3_SECRET_KEY")
    remote = get_storage()
    if not isinstance(remote, S3ObjectStorage):
        raise SystemExit("Хранилище не S3")
    disk = disk_storage(Path(settings.upload_dir))
    for folder in ("avatars", "recommendations"):
        print(f"{folder}: скопировано {copy_prefix(disk, remote, folder)}")


if __name__ == "__main__":
    main()
