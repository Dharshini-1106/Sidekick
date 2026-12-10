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
    """Response for GET /api/health – basic liveness check."""

    status: str
    app: str
    version: str
