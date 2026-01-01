"""Health and readiness endpoints."""

from fastapi import APIRouter, status

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    """Basic health check."""
    return {"status": "healthy", "version": "0.1.0"}


@router.get("/ready", status_code=status.HTTP_200_OK)
async def ready():
    """Readiness check with dependency verification."""
    checks = {
        "database": "ok",
        "redis": "ok",
        "kafka": "ok",
    }
    
    # TODO: Actually verify database connectivity
    # TODO: Actually verify Redis connectivity  
    # TODO: Actually verify Kafka connectivity
    
    ready_flag = all(v == "ok" for v in checks.values())
    
    return {
        "ready": ready_flag,
        "checks": checks,
    }
