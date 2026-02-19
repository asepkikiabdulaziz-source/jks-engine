"""
Routers module for JKS Backend API
Separated by domain for better maintainability
"""

from .auth import router as auth_router
from .user_management import router as user_management_router
from .plan_management import router as plan_management_router
from .boundary_services import router as boundary_services_router
from .assignment_services import router as assignment_services_router
from .salesman import router as salesman_router
from .data import router as data_router
from .position_history import router as position_history_router
from .routing import router as routing_router
from .permissions import router as permissions_router
from .static_pages import router as static_pages_router
from .dashboard import router as dashboard_router

__all__ = [
    "auth_router",
    "user_management_router",
    "plan_management_router",
    "boundary_services_router",
    "assignment_services_router",
    "salesman_router",
    "data_router",
    "position_history_router",
    "routing_router",
    "permissions_router",
    "static_pages_router",
    "dashboard_router",
]

