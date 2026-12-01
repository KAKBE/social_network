"""Avatar and recommendation photo files in the upload directory."""

from pathlib import Path

from fastapi import HTTPException, status

from app.config import settings


def avatar_dir() -> Path:
    path = Path(settings.upload_dir) / "avatars"
    path.mkdir(parents=True, exist_ok=True)
    return path


def avatar_file(name: str) -> Path:
    if "/" in name or "\\" in name or ".." in name:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет")
    directory = avatar_dir().resolve()
    path = (directory / name).resolve()
    if path.parent != directory or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет")
    return path


def avatar_media_type(path: Path) -> str:
    if path.suffix == ".png":
        return "image/png"
    if path.suffix == ".webp":
        return "image/webp"
    return "image/jpeg"


def remove_photo_file(name: str) -> None:
    if "/" in name or "\\" in name or ".." in name:
        return
    directory = photo_dir().resolve()
    path = (directory / name).resolve()
    if path.parent == directory and path.is_file():
        path.unlink()


PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


MAX_RECOMMENDATION_PHOTOS = 5


def photo_dir() -> Path:
    path = Path(settings.upload_dir) / "recommendations"
    path.mkdir(parents=True, exist_ok=True)
    return path


def stored_photo(name: str) -> Path:
    if "/" in name or "\\" in name or ".." in name:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет")
    directory = photo_dir().resolve()
    path = (directory / name).resolve()
    if path.parent != directory or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фото нет")
    return path
