from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from contextlib import asynccontextmanager

from app.core.config import settings
from app.core.exception_handlers import global_exception_handler, validation_exception_handler
from app.core.rate_limit import limiter
from app.core.logger import logger
from app.routers import (
    assignment_services_router,
    auth_router,
    boundary_services_router,
    dashboard_router,
    data_router,
    permissions_router,
    plan_management_router,
    position_history_router,
    routing_router,
    salesman_router,
    static_pages_router,
    user_management_router,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager untuk startup dan shutdown events.
    """
    # Startup
    logger.info("🚀 JKS SFA Engine V2.5 starting up...")
    logger.info(f"Environment: {settings.environment}")
    logger.info(f"Log level: {settings.log_level}")
    yield
    # Shutdown
    logger.info("🛑 JKS SFA Engine V2.5 shutting down gracefully...")
    logger.info("Cleanup completed")


from fastapi.staticfiles import StaticFiles

app = FastAPI(
    title="JKS SFA Engine V25 (Modular & Fast)",
    lifespan=lifespan
)

# Serves build artifacts from 'dist/assets'
# We check if directory exists to avoid errors during dev/test if build missing
import os
if os.path.exists("dist/assets"):
    app.mount("/assets", StaticFiles(directory="dist/assets"), name="assets")



# --- RATE LIMITING ---
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# --- EXCEPTION HANDLERS ---
# Handler untuk validation errors (422) - harus sebelum global handler
app.add_exception_handler(RequestValidationError, validation_exception_handler)
# Global handler untuk semua exception lainnya
app.add_exception_handler(Exception, global_exception_handler)


# --- CORS MIDDLEWARE (SECURE) ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


# --- ROUTERS ---
app.include_router(static_pages_router)
app.include_router(auth_router)
app.include_router(user_management_router)
app.include_router(plan_management_router)
app.include_router(routing_router)
app.include_router(boundary_services_router)
app.include_router(assignment_services_router)
app.include_router(salesman_router)
app.include_router(data_router)
app.include_router(position_history_router)
app.include_router(permissions_router)
app.include_router(dashboard_router)


