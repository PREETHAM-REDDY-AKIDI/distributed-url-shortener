"""
FastAPI application entry point.
Uses the app factory pattern for testability and clean initialization.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import close_db, engine
from app.core.redis import close_redis, init_redis
from app.middleware.rate_limiter import RateLimitMiddleware

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.
    Manages startup and shutdown of database and Redis connections.
    """
    # ── Startup ──
    logger.info("Starting up %s v%s", settings.APP_NAME, settings.APP_VERSION)

    # Initialize Redis
    try:
        await init_redis()
        logger.info("Redis connection established.")
    except Exception as e:
        logger.warning("Failed to connect to Redis: %s. Caching and rate limiting disabled.", e)

    # Initialize DB tables for development/runtime
    from app.core.database import init_db
    await init_db()

    # Start background Click Batch Worker & GeoIP Updater
    from app.analytics.worker import click_batch_worker
    from app.analytics.geoip_updater import geoip_updater

    click_batch_worker.start()
    await geoip_updater.check_and_update()
    geoip_updater.start_auto_update_scheduler()

    logger.info("Application startup complete.")

    yield

    # ── Shutdown ──
    logger.info("Shutting down...")
    await click_batch_worker.stop()
    await geoip_updater.stop()
    await close_redis()
    await close_db()
    logger.info("Shutdown complete.")


def create_app() -> FastAPI:
    """
    Application factory. Creates and configures the FastAPI instance.
    """
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "A scalable URL shortening service with analytics, authentication, "
            "and admin management. Generates unique short URLs, redirects users "
            "efficiently, and tracks comprehensive usage statistics."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # ── Middleware ────────────────────────────────────────────
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Rate limiting
    app.add_middleware(RateLimitMiddleware)

    # Prometheus metrics (optional — fails gracefully)
    try:
        from prometheus_fastapi_instrumentator import Instrumentator
        Instrumentator().instrument(app).expose(app, endpoint="/metrics")
        logger.info("Prometheus metrics enabled at /metrics")
    except ImportError:
        logger.info("prometheus-fastapi-instrumentator not installed. Metrics disabled.")

    # ── Routers ──────────────────────────────────────────────
    from app.auth.router import router as auth_router
    from app.urls.router import api_router as urls_api_router
    from app.urls.router import redirect_router
    from app.analytics.router import router as analytics_router
    from app.admin.router import router as admin_router

    app.include_router(auth_router)
    app.include_router(urls_api_router)
    app.include_router(analytics_router)
    app.include_router(admin_router)

    # ── Health Check ─────────────────────────────────────────
    @app.get("/health", tags=["Health"])
    async def health_check():
        """Basic health check endpoint."""
        return {
            "status": "healthy",
            "service": settings.APP_NAME,
            "version": settings.APP_VERSION,
        }

    # ── Static Frontend UI ───────────────────────────────────
    import os
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import FileResponse

    if os.path.exists("static"):
        app.mount("/static", StaticFiles(directory="static"), name="static")

        @app.get("/", include_in_schema=False)
        @app.get("/dashboard", include_in_schema=False)
        async def serve_frontend():
            return FileResponse("static/index.html")

    # Redirect router LAST (catches /{short_code})
    app.include_router(redirect_router)

    return app


# Create the application instance
app = create_app()
