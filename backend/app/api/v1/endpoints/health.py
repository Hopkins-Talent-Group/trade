"""Health check endpoints."""

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/health", summary="Health check")
async def health(request: Request):
    return {
        "status": "ok",
        "version": request.app.version,
        "research_only": True,
        "autonomous_execution": False,
    }
