"""Health route: GET /api/health (Phase 4 now includes database status).

A health endpoint is a tiny "are you alive?" check:
- database connected     -> {"status": "healthy",  "database": "connected"}
- database not set up    -> {"status": "degraded", "database": "not_configured"}
- database unreachable   -> {"status": "degraded", "database": "unavailable"}

HTTP 200 is returned in all cases so the API process itself is reported
as up; callers must read the `database` field for the honest DB state.
No connection strings or credentials are ever included.
"""

from fastapi import APIRouter

from app.core.config import (
    APP_NAME,
    APP_VERSION,
    auth_required,
    get_ai_provider,
    get_gemini_model,
    get_openrouter_model,
    is_gemini_configured,
    is_openrouter_configured,
    is_mongodb_configured,
)
from app.db.mongodb import mongo_manager
from app.schemas.common import HealthResponse

router = APIRouter(prefix="/api", tags=["Health"])


def _database_status() -> str:
    """Derive the honest database status without leaking any secrets."""
    if mongo_manager.database is not None:
        return "connected" if mongo_manager.ping() else "unavailable"
    if mongo_manager.status == "connected":
        return "connected"
    if not is_mongodb_configured():
        # Fresh clone / tests: no URI set yet. After a shutdown the
        # manager says "disconnected", which is also accurate then.
        return mongo_manager.status if mongo_manager.status == "disconnected" else "not_configured"
    return "unavailable"


@router.get("/health", response_model=HealthResponse, summary="Check backend health")
def get_health() -> HealthResponse:
    """Report app liveness plus accurate MongoDB connection status."""
    database_status = _database_status()
    provider = get_ai_provider()
    if provider == "gemini":
        ai_configured, ai_model = is_gemini_configured(), get_gemini_model()
    else:
        ai_configured, ai_model = is_openrouter_configured(), get_openrouter_model()
    return HealthResponse(
        status="healthy" if database_status == "connected" else "degraded",
        app=APP_NAME,
        version=APP_VERSION,
        database=database_status,
        ai_configured=ai_configured,
        ai_provider=provider,
        ai_model=ai_model,
        auth_required=auth_required(),
    )
