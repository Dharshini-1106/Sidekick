"""Health route: GET /api/health.

A health endpoint is a tiny "are you alive?" check. Monitoring tools,
and later our own frontend setup checks, can call it without any login,
database, or AI involved.
"""

from fastapi import APIRouter

from app.core.config import APP_NAME, APP_VERSION
from app.schemas.common import HealthResponse

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Check backend health")
def get_health() -> HealthResponse:
    """Return a fixed healthy status with the app name and API version."""
    return HealthResponse(
        status="healthy",
        app=APP_NAME,
        version=APP_VERSION,
    )
