from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.exception_handlers import global_exception_handler, validation_exception_handler
from app.core.rate_limit import limiter
from app.routers import (
    assignment_services_router,
    auth_router,
    boundary_services_router,
    dashboard_router,
    data_router,
    permissions_router,
    plan_management_router,
    position_history_router,
    salesman_router,
    static_pages_router,
    user_management_router,
)


app = FastAPI(title="JKS SFA Engine V25 (Modular & Fast)")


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
app.include_router(boundary_services_router)
app.include_router(assignment_services_router)
app.include_router(salesman_router)
app.include_router(data_router)
app.include_router(position_history_router)
app.include_router(permissions_router)
app.include_router(dashboard_router)


