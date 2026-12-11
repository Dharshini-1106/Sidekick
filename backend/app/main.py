"""PrepMate AI backend entry point (Phase 4: FastAPI + MongoDB/PyMongo).

Run from the backend folder:
    .\\venv\\Scripts\\Activate.ps1
    uvicorn app.main:app --reload --port 8000

Startup (lifespan) tries to connect to MongoDB when MONGODB_URI is set,
verifies it with ping, and prepares collections/indexes. Shutdown closes
the client. If MongoDB is missing or unreachable the app still starts,
but /api/health honestly reports the database as not_configured /
unavailable — it never pretends to be connected.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.adaptive import router as adaptive_router
from app.api.routes.agent import router as agent_router
from app.api.routes.assistant import router as assistant_router
from app.api.routes.auth import router as auth_router
from app.api.routes.ai import router as ai_router
from app.api.routes.feedback import router as feedback_router
from app.api.routes.health import router as health_router
from app.api.routes.learning_plan import router as learning_plan_router
from app.api.routes.practice import router as practice_router
from app.api.routes.profile import router as profile_router
from app.api.routes.sessions import router as sessions_router
from app.core.config import (
    APP_DESCRIPTION,
    APP_NAME,
    APP_VERSION,
    get_cors_origins,
    get_mongodb_db_name,
    get_mongodb_uri,
    is_mongodb_configured,
)
from app.db.mongodb import DatabaseConnectionError, mongo_manager
from app.schemas.common import RootResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Connect to MongoDB at startup; always close the client at shutdown."""
    uri = get_mongodb_uri()
    if is_mongodb_configured(uri):
        try:
            database = mongo_manager.connect(uri, get_mongodb_db_name())
            app.state.database = database
            logger.info("Connected to MongoDB database '%s'.", mongo_manager.db_name)
        except DatabaseConnectionError as exc:
            # Degraded, not fake: health endpoint will report "unavailable".
            app.state.database = None
            logger.warning("MongoDB unavailable at startup: %s", exc)
    else:
        app.state.database = None
        logger.info(
            "MONGODB_URI is not configured (backend/.env missing or placeholder); "
            "database features are disabled. See docs/DATABASE.md."
        )

    yield

    mongo_manager.close()
    app.state.database = None
    logger.info("MongoDB client closed.")


# FastAPI application: title/description/version appear in /docs and /redoc.
app = FastAPI(
    title=APP_NAME,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
    lifespan=lifespan,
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
# Phase 5: student onboarding/profile routes under /api/profile.
app.include_router(profile_router)
# Phase 15: OpenRouter connectivity test + status under /api/ai (backend only).
app.include_router(ai_router)
# Phase 7: first LangGraph agent turn under /api/agent/chat.
app.include_router(agent_router)
# Phase 8: personalized learning plans under /api/learning-plan.
app.include_router(learning_plan_router)
# Phase 9: personalized learning assistant chat under /api/assistant.
app.include_router(assistant_router)
# Phase 10: practice questions + evaluation under /api/practice.
app.include_router(practice_router)
# Phase 11: feedback collection + persistent memory.
app.include_router(feedback_router)
# Phase 12: adaptive learning recommendations.
app.include_router(adaptive_router)
# Phase 13: session history + Session 1 vs Session 5 comparison.
app.include_router(sessions_router)
# Authentication: register / login / me (all user-specific routes above
# additionally require a verified bearer token via get_current_user).
app.include_router(auth_router)


@app.exception_handler(DatabaseConnectionError)
async def database_connection_error_handler(request: Request, exc: DatabaseConnectionError):
    """Safety net: any DatabaseConnectionError escaping a route/dependency
    becomes a clean 503. The exception text is never sent to clients."""
    logger.warning("Database unavailable during request: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database is unavailable. Please try again later."},
    )


@app.get("/", response_model=RootResponse, tags=["Root"], summary="Backend root")
def read_root() -> RootResponse:
    """Simple welcome response confirming the backend is running."""
    return RootResponse(
        message="PrepMate AI backend is running",
        app=APP_NAME,
        version=APP_VERSION,
    )
