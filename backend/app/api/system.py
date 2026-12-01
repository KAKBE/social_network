"""Health check, client configuration and map-open measurements."""

import csv
import io
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request, Response, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, client_address, is_loopback
from app.config import settings
from app.models import PerfSample
from app.schemas import ClientConfigOut, PerfSampleIn

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/config")
def client_config() -> ClientConfigOut:
    return ClientConfigOut(tile_url=settings.tile_url, tile_attribution=settings.tile_attribution)


@router.post("/perf", status_code=status.HTTP_204_NO_CONTENT)
def save_perf_sample(
    body: PerfSampleIn,
    user: CurrentUser,
    session: DbSession,
    user_agent: Annotated[str, Header()] = "",
) -> None:
    session.add(PerfSample(**body.model_dump(), user_agent=user_agent[:400]))
    session.commit()


PERF_COLUMNS = [
    "series",
    "seq",
    "total_ms",
    "dom_ready_ms",
    "feed_ms",
    "server_ms",
    "markers",
    "navigation_type",
    "user_agent",
    "created_at",
]


@router.get("/perf.csv")
def export_perf_samples(request: Request, session: DbSession) -> Response:
    if not is_loopback(client_address(request)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Выгрузка замеров доступна только с этого компьютера")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(PERF_COLUMNS)
    for sample in session.scalars(select(PerfSample).order_by(PerfSample.id)):
        writer.writerow([getattr(sample, column) for column in PERF_COLUMNS])
    return Response(buffer.getvalue(), media_type="text/csv; charset=utf-8")
