"""FastAPI application main entry point."""

from contextlib import asynccontextmanager
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.app.config import get_settings
from src.app.db.session import init_db, engine
from src.app.observability.logging import logger

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan context manager."""
    logger.info("app_startup", environment=settings.environment, version=settings.app_version)
    await init_db()
    yield
    await engine.dispose()
    logger.info("app_shutdown")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="High-performance food delivery platform backend",
    lifespan=lifespan,
)


# Middleware: Request ID propagation
@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """Add request ID to headers and context."""
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-Id"] = request_id
    return response


# Health endpoints
@app.get("/health")
async def health():
    """Basic health check."""
    return {"status": "ok", "version": settings.app_version}


@app.get("/ready")
async def ready():
    """Readiness check with dependency verification."""
    checks = {
        "database": "pending",
        "redis": "pending",
        "kafka": "pending",
    }
    
    # TODO: Verify database connectivity
    # TODO: Verify Redis connectivity
    # TODO: Verify Kafka connectivity
    
    ready_flag = all(v == "ok" for v in checks.values())
    
    return {
        "ready": ready_flag,
        "checks": checks,
    }


# Mount routers
from src.app.api.v1.orders import router as orders_router
from src.app.api.v1.health import router as health_router
from src.app.api.v1.restaurants import router as restaurants_router

app.include_router(orders_router, prefix="/api/v1")
app.include_router(health_router, prefix="/api/v1")
app.include_router(restaurants_router, prefix="/api/v1")
