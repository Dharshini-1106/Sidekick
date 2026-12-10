"""PrepMate AI backend entry point (Phase 3 foundation).

Run from the backend folder:
    .\\venv\\Scripts\\Activate.ps1
    uvicorn app.main:app --reload --port 8000

This phase registers only GET / and GET /api/health.
No MongoDB, Gemini, LangGraph, auth, or student endpoints exist yet.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.health import router as health_router
from app.core.config import (
    APP_DESCRIPTION,
    APP_NAME,
    APP_VERSION,
    get_cors_origins,
)
from app.schemas.common import RootResponse

# FastAPI application: title/description/version appear in /docs and /redoc.
app = FastAPI(
    title=APP_NAME,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
)

# CORS = Cross-Origin Resource Sharing. The React app (port 5173) and this
# API (port 8000) are different origins, so browsers would block requests
# unless we explicitly allow the frontend origins here.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Attach route groups. Health routes live under /api (see health.py).
app.include_router(health_router)


@app.get("/", response_model=RootResponse, tags=["Root"], summary="Backend root")
def read_root() -> RootResponse:
    """Simple welcome response confirming the backend is running."""
    return RootResponse(
        message="PrepMate AI backend is running",
        app=APP_NAME,
        version=APP_VERSION,
    )
