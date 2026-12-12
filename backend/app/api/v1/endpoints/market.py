"""Public USD market observations published atomically by the collector."""

from fastapi import APIRouter, HTTPException, Response

from app.core.config import settings
from app.market_data import read_snapshot

router = APIRouter()


@router.get("/market/collection")
def market_collection(response: Response):
    headers = {"Cache-Control": "no-store"}
    try:
        snapshot = read_snapshot(settings.MARKET_DATA_DIR)
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Market collection unavailable", headers=headers) from exc

    response.headers.update(headers)
    return snapshot
