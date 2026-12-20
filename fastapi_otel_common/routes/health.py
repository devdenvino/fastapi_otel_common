"""Health check endpoints for application monitoring.

Provides Kubernetes-compatible health probes:
- /healthz: Liveness probe - indicates if the application is running
- /readyz: Readiness probe - indicates if the application can accept traffic
- /livez: Alias for liveness probe
- /startupz: Startup probe - indicates if the application has started successfully
"""
from datetime import datetime
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import DB_HOST, DB_NAME, DB_PORT
from ..database.db import get_db_session_with_async_context
from ..logging.logger import get_logger

router = APIRouter(tags=["health"])
logger = get_logger(__name__)

# Track startup completion
_startup_complete = False
_startup_time = datetime.utcnow()


def mark_startup_complete() -> None:
    """Mark the application as having completed startup."""
    global _startup_complete, _startup_time
    _startup_complete = True
    _startup_time = datetime.utcnow()


async def check_database() -> Dict[str, Any]:
    """Check database connectivity.
    
    Returns:
        dict: Database health status
    """
    try:
        async with get_db_session_with_async_context() as session:
            result = await session.execute(text("SELECT 1"))
            result.scalar()
            return {
                "status": "healthy",
                "host": DB_HOST,
                "port": DB_PORT,
                "database": DB_NAME,
            }
    except Exception as e:
        logger.exception(f"Database health check failed: {str(e)}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "host": DB_HOST,
            "port": DB_PORT,
            "database": DB_NAME,
        }


@router.get("/healthz")
@router.get("/livez")
async def liveness() -> dict:
    """Liveness probe endpoint.
    
    Indicates whether the application is running. This should only fail if the
    application is completely broken and needs to be restarted.
    
    Returns:
        dict: Simple status indicator
    """
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}


@router.get("/readyz")
async def readiness(response: Response) -> dict:
    """Readiness probe endpoint.
    
    Indicates whether the application is ready to accept traffic. Only the
    database is checked.
    
    Args:
        response: FastAPI response object to set status code
        
    Returns:
        dict: Readiness status per dependency
    """
    # Only the database is checked: probing the identity provider would tie readiness to it.
    # This endpoint is unauthenticated, so report status only. The check logs the details.
    db_status = (await check_database())["status"]
    checks = {"database": {"status": db_status}}
    all_healthy = db_status == "healthy"

    # Set appropriate status code
    if not all_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    
    return {
        "status": "ready" if all_healthy else "not_ready",
        "timestamp": datetime.utcnow().isoformat(),
        "checks": checks,
    }


@router.get("/startupz")
async def startup(response: Response) -> dict:
    """Startup probe endpoint.
    
    Indicates whether the application has completed its startup sequence.
    Used by Kubernetes to know when to switch from startup to liveness probes.
    
    Args:
        response: FastAPI response object to set status code
        
    Returns:
        dict: Startup status
    """
    if not _startup_complete:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "starting",
            "timestamp": datetime.utcnow().isoformat(),
        }
    
    return {
        "status": "started",
        "timestamp": datetime.utcnow().isoformat(),
        "startup_time": _startup_time.isoformat(),
    }


# Backward compatibility - keep the old endpoint
@router.get("/health")
async def health() -> dict:
    """Legacy health check endpoint.
    
    Deprecated: Use /healthz, /readyz, or /livez instead.
    
    Returns:
        dict: Simple status indicator
    """
    return {"status": "ok"}