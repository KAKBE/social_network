"""Address search and reverse geocoding."""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.geocoding import GeocoderUnavailable, geocoder
from app.schemas import GeocodeIn, GeocodeItemOut, GeocodeOut, ReverseIn, ReverseOut

router = APIRouter()


@router.post("/geocode")
def geocode(body: GeocodeIn, user: CurrentUser, session: DbSession) -> GeocodeOut:
    try:
        results, cached = geocoder.search(session, body.query)
    except GeocoderUnavailable as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Поиск адреса недоступен, отметьте место на карте вручную",
        ) from exc
    return GeocodeOut(
        results=[
            GeocodeItemOut(display_name=r.display_name, lat=r.lat, lon=r.lon, city=r.city) for r in results
        ],
        cached=cached,
    )


@router.post("/geocode/reverse")
def reverse_geocode(body: ReverseIn, user: CurrentUser, session: DbSession) -> ReverseOut:
    try:
        address, city, cached = geocoder.reverse(session, body.lat, body.lon)
    except GeocoderUnavailable as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Адрес точки недоступен, место можно сохранить без адреса",
        ) from exc
    return ReverseOut(address=address, city=city, cached=cached)
