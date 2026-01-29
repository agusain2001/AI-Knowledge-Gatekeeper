"""
AI Knowledge Gatekeeper - Main Application

FastAPI application entry point.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.logging_config import setup_logging, get_logger
from app.models.database import init_db, close_db
from app.routes.gatekeeper import router as gatekeeper_router
from app.routes.documents import router as documents_router
from app.routes.policies import router as policies_router
from app.routes.auth import router as auth_router
from app.routes.audit import router as audit_router
from app.routes.escalations import router as escalations_router
from app.routes.tenants import router as tenants_router
from app.routes.dashboard import router as dashboard_router
from app.schemas.responses import HealthResponse, ErrorResponse

# Setup logging
setup_logging()
logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info(
        "Starting AI Knowledge Gatekeeper",
        version=settings.app_version,
        debug=settings.debug,
    )
    
    try:
        await init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.error("Failed to initialize database", error=str(e))
        # Continue anyway - database might not be required for all endpoints
    
    yield
    
    # Shutdown
    logger.info("Shutting down AI Knowledge Gatekeeper")
    await close_db()


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    description="""
    # AI Knowledge Gatekeeper
    
    A control layer for AI knowledge systems that decides:
    - **Can this question be answered?**
    - **From which sources?**
    - **With what confidence?**
    - **Or should the system refuse and escalate?**
    
    ## Key Features
    
    - **Query Analysis**: Classifies intent, detects risk, estimates ambiguity
    - **Policy Engine**: Rule-based decision making (not AI-driven)
    - **Retrieval Layer**: Hybrid search with access control
    - **Answer Engine**: Grounded responses with mandatory citations
    - **Response Validator**: Final safety check before response
    - **Full Auditability**: Complete decision logging
    
    ## Philosophy
    
    This system is impressive not because it uses AI, but because it **controls AI responsibly**.
    Refusal is a feature, not a failure.
    """,
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Exception handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error=f"HTTP_{exc.status_code}",
            message=exc.detail,
            request_id=request.headers.get("X-Request-ID"),
        ).model_dump(),
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    logger.error(
        "Unhandled exception",
        error=str(exc),
        error_type=type(exc).__name__,
        path=request.url.path,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error="INTERNAL_ERROR",
            message="An unexpected error occurred",
            request_id=request.headers.get("X-Request-ID"),
        ).model_dump(),
    )


# Include routers
app.include_router(auth_router)
app.include_router(gatekeeper_router)
app.include_router(documents_router)
app.include_router(policies_router)
app.include_router(audit_router)
app.include_router(escalations_router)
app.include_router(tenants_router)
app.include_router(dashboard_router)


# Health check endpoint
@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Health check",
    description="Check the health status of the Gatekeeper service."
)
async def health_check() -> HealthResponse:
    """Check service health."""
    components = {}
    overall_status = "healthy"
    
    # Check database
    try:
        from app.models.database import async_session_maker
        async with async_session_maker() as session:
            await session.execute("SELECT 1")
        components["database"] = {"status": "healthy"}
    except Exception as e:
        components["database"] = {"status": "unhealthy", "error": str(e)}
        overall_status = "degraded"
    
    # Check vector store
    try:
        from app.components.vector_store import get_vector_store
        vs = get_vector_store()
        count = vs.count()
        components["vector_store"] = {
            "status": "healthy",
            "document_count": count,
        }
    except Exception as e:
        components["vector_store"] = {"status": "unhealthy", "error": str(e)}
        overall_status = "degraded"
    
    # Check LLM client
    try:
        from app.components.llm_client import get_llm_client
        llm = get_llm_client()
        has_key = bool(llm.api_key)
        components["llm"] = {
            "status": "healthy" if has_key else "degraded",
            "configured": has_key,
            "model": llm.model,
        }
        if not has_key:
            overall_status = "degraded"
    except Exception as e:
        components["llm"] = {"status": "unhealthy", "error": str(e)}
        overall_status = "degraded"
    
    return HealthResponse(
        status=overall_status,
        version=settings.app_version,
        components=components,
        timestamp=datetime.now(timezone.utc),
    )


# Root endpoint
@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information."""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "description": "AI Knowledge Gatekeeper - Control layer for AI knowledge systems",
        "docs": "/docs",
        "health": "/health",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )
