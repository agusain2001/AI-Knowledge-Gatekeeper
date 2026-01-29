"""
AI Knowledge Gatekeeper - Routes Package
"""

from app.routes.gatekeeper import router as gatekeeper_router
from app.routes.documents import router as documents_router
from app.routes.policies import router as policies_router
from app.routes.auth import router as auth_router
from app.routes.audit import router as audit_router
from app.routes.escalations import router as escalations_router
from app.routes.tenants import router as tenants_router
from app.routes.dashboard import router as dashboard_router

__all__ = [
    "gatekeeper_router",
    "documents_router",
    "policies_router",
    "auth_router",
    "audit_router",
    "escalations_router",
    "tenants_router",
    "dashboard_router",
]
