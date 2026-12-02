"""Public USD market observations published atomically by the collector."""

import json

from fastapi import APIRouter, HTTPException, Response

from app.core.config import settings

router = APIRouter()


@router.get("/market/collection")
def market_collection(response: Response):
    headers = {"Cache-Control": "no-store"}
    try:
        snapshot = json.loads((settings.MARKET_DATA_DIR / "latest.json").read_bytes())
        if (
            not isinstance(snapshot, dict)
            or snapshot.get("currency") != "USD"
            or not isinstance(snapshot.get("series"), list)
        ):
            raise ValueError("Invalid collector snapshot")
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Market collection unavailable", headers=headers) from exc

    response.headers.update(headers)
    return snapshot
