"""Shared Pydantic response schemas (Phase 3).

Pydantic models describe the exact JSON shape an endpoint returns.
FastAPI uses them to validate responses and to build /docs automatically.
"""

from pydantic import BaseModel


class RootResponse(BaseModel):
    """Response for GET / – confirms the backend process is running."""

    message: str
    app: str
    version: str


class HealthResponse(BaseModel):
    """Response for GET /api/health – basic liveness + database status.

    `status` is "healthy" only when the database is connected.
    `database` is one of: "connected", "not_configured", "unavailable",
    "disconnected". It never contains connection strings or credentials.
    """

    status: str
    app: str
    version: str
    database: str
    ai_configured: bool = False
    ai_provider: str = ""
    ai_model: str = ""
    auth_required: bool = True
