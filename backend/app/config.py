import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    tile_url: str
    tile_attribution: str
    geocoder_url: str
    geocoder_user_agent: str
    geocoder_min_interval_s: float
    frontend_dist: str
    upload_dir: str
    session_ttl_days: float
    s3_endpoint: str
    s3_region: str
    s3_bucket: str
    s3_access_key: str
    s3_secret_key: str


def load_local_env(path: Path | None = None) -> None:
    """Fill unset variables from the gitignored .env. The process environment wins."""
    env_file = path if path is not None else Path(__file__).resolve().parents[2] / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def load_settings() -> Settings:
    return Settings(
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://posledu:posledu@localhost:5432/posledu",
        ),
        # Tile and geocoder endpoints are configuration, not code: the OSM policies require
        # that the provider can be switched without a software update.
        tile_url=os.getenv("TILE_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png"),
        tile_attribution=os.getenv(
            "TILE_ATTRIBUTION",
            '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
        ),
        geocoder_url=os.getenv("GEOCODER_URL", "https://nominatim.openstreetmap.org/search"),
        geocoder_user_agent=os.getenv(
            "GEOCODER_USER_AGENT",
            "PoSledu-PoC/0.1 (student project HSE MIEM; contact: aaveretnov@edu.hse.ru)",
        ),
        geocoder_min_interval_s=float(os.getenv("GEOCODER_MIN_INTERVAL_S", "1.0")),
        frontend_dist=os.getenv(
            "FRONTEND_DIST",
            os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"),
        ),
        upload_dir=os.getenv(
            "UPLOAD_DIR",
            os.path.join(os.path.dirname(__file__), "..", "..", "uploads"),
        ),
        session_ttl_days=positive(float(os.getenv("SESSION_TTL_DAYS", "30")), "SESSION_TTL_DAYS"),
        # Empty S3_BUCKET keeps photos in UPLOAD_DIR. A name switches uploads to that private bucket.
        s3_endpoint=os.getenv("S3_ENDPOINT", ""),
        s3_region=os.getenv("S3_REGION", ""),
        s3_bucket=os.getenv("S3_BUCKET", ""),
        s3_access_key=os.getenv("S3_ACCESS_KEY", ""),
        s3_secret_key=os.getenv("S3_SECRET_KEY", ""),
    )


def positive(value: float, name: str) -> float:
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero, got {value}")
    return value


load_local_env()
settings = load_settings()
