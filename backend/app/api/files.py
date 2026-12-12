"""Avatar and recommendation photo files.

Callers keep using folder names and stored file names. This module turns them
into storage keys and into HTTP errors.
"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.storage import StorageNotFound, StorageUnavailable, get_storage, media_type_for, object_key

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
MAX_RECOMMENDATION_PHOTOS = 5


def save_named(folder: str, name: str, data: bytes) -> None:
    try:
        get_storage().put(object_key(folder, name), data, media_type_for(name))
    except StorageUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Хранилище фотографий недоступно") from exc


def read_named(folder: str, name: str) -> tuple[bytes, str]:
    try:
        return get_storage().get(object_key(folder, name))
    except StorageNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет") from exc
    except StorageUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Хранилище фотографий недоступно") from exc


def remove_named(folder: str, name: str) -> None:
    """Drop a file after the database commit. A storage outage leaves an unreferenced object."""
    if not name:
        return
    try:
        get_storage().delete(object_key(folder, name))
    except (StorageNotFound, StorageUnavailable):
        return


def commit_named(session: Session, folder: str, name: str) -> None:
    """Commit the row that points at name. If the commit fails, remove the object just written."""
    try:
        session.commit()
    except Exception:
        session.rollback()
        remove_named(folder, name)
        raise


def remove_photo_file(name: str) -> None:
    remove_named("recommendations", name)
