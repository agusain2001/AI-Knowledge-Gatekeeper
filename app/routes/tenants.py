"""
AI Knowledge Gatekeeper - Tenant Routes

API endpoints for multi-tenant management.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.auth import get_current_user, require_roles, Role, User
from app.components.multi_tenant import (
    get_tenant_manager,
    TenantManager,
    Tenant,
    TenantConfig,
    TenantStatus,
)
from app.logging_config import get_logger

logger = get_logger("routes.tenants")

router = APIRouter(prefix="/api/v1/tenants", tags=["Tenants"])


# ==============================================================================
# Schemas
# ==============================================================================

class TenantConfigRequest(BaseModel):
    """Tenant configuration."""
    max_queries_per_hour: int = Field(default=1000, ge=0)
    max_documents: int = Field(default=10000, ge=0)
    max_policies: int = Field(default=100, ge=0)
    enable_escalation: bool = True
    enable_time_decay: bool = True
    enable_audit_export: bool = True
    min_confidence_override: float | None = Field(default=None, ge=0.0, le=1.0)
    high_risk_confidence_override: float | None = Field(default=None, ge=0.0, le=1.0)


class TenantCreateRequest(BaseModel):
    """Request to create a tenant."""
    name: str = Field(..., min_length=1, max_length=200)
    slug: str = Field(..., min_length=1, max_length=50, pattern=r"^[a-z0-9-]+$")
    config: TenantConfigRequest | None = None
    metadata: dict[str, Any] | None = None


class TenantUpdateRequest(BaseModel):
    """Request to update a tenant."""
    name: str | None = Field(default=None, min_length=1, max_length=200)
    status: str | None = Field(default=None, description="active, suspended, trial")
    config: TenantConfigRequest | None = None
    metadata: dict[str, Any] | None = None


class TenantResponse(BaseModel):
    """Tenant response model."""
    id: str
    name: str
    slug: str
    status: str
    created_at: str
    updated_at: str
    config: dict[str, Any]
    usage: dict[str, int]
    metadata: dict[str, Any]


class TenantListResponse(BaseModel):
    """List of tenants response."""
    tenants: list[dict[str, Any]]
    total: int


class TenantStatsResponse(BaseModel):
    """Tenant statistics response."""
    total_tenants: int
    active_tenants: int
    suspended_tenants: int
    total_queries: int
    total_documents: int


# ==============================================================================
# Dependencies
# ==============================================================================

def get_tenant_mgr() -> TenantManager:
    """Get the tenant manager."""
    return get_tenant_manager()


# ==============================================================================
# Endpoints
# ==============================================================================

@router.get("", response_model=TenantListResponse)
async def list_tenants(
    status: str | None = Query(None, description="Filter by status"),
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: TenantManager = Depends(get_tenant_mgr),
):
    """
    List all tenants.
    
    Requires ADMIN role.
    """
    status_enum = None
    if status:
        try:
            status_enum = TenantStatus(status.lower())
        except ValueError:
            pass
    
    tenants = manager.list_tenants(status=status_enum)
    
    return TenantListResponse(
        tenants=[t.to_dict() for t in tenants],
        total=len(tenants),
    )


@router.get("/stats", response_model=TenantStatsResponse)
async def get_tenant_stats(
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: TenantManager = Depends(get_tenant_mgr),
):
    """Get tenant statistics."""
    stats = manager.get_stats()
    return TenantStatsResponse(**stats)


@router.post("", response_model=dict[str, Any])
async def create_tenant(
    request: TenantCreateRequest,
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: TenantManager = Depends(get_tenant_mgr),
):
    """
    Create a new tenant.
    
    Slug must be unique and URL-friendly (lowercase letters, numbers, hyphens).
    """
    config = None
    if request.config:
        config = TenantConfig(
            max_queries_per_hour=request.config.max_queries_per_hour,
            max_documents=request.config.max_documents,
            max_policies=request.config.max_policies,
            enable_escalation=request.config.enable_escalation,
            enable_time_decay=request.config.enable_time_decay,
            enable_audit_export=request.config.enable_audit_export,
            min_confidence_override=request.config.min_confidence_override,
            high_risk_confidence_override=request.config.high_risk_confidence_override,
        )
    
    try:
        tenant = manager.create_tenant(
            name=request.name,
            slug=request.slug,
            config=config,
            metadata=request.metadata,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    
    return {
        "success": True,
        "tenant": tenant.to_dict(),
    }


@router.get("/{tenant_id}", response_model=dict[str, Any])
async def get_tenant(
    tenant_id: str,
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: TenantManager = Depends(get_tenant_mgr),
):
    """Get a specific tenant."""
    tenant = manager.get_tenant(tenant_id)
    
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found",
        )
    
    return tenant.to_dict()


@router.get("/by-slug/{slug}", response_model=dict[str, Any])
async def get_tenant_by_slug(
    slug: str,
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: TenantManager = Depends(get_tenant_mgr),
):
    """Get a tenant by slug."""
    tenant = manager.get_tenant_by_slug(slug)
    
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found",
        )
    
    return tenant.to_dict()


@router.patch("/{tenant_id}", response_model=dict[str, Any])
async def update_tenant(
    tenant_id: str,
    request: TenantUpdateRequest,
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: TenantManager = Depends(get_tenant_mgr),
):
    """Update a tenant."""
    status_enum = None
    if request.status:
        try:
            status_enum = TenantStatus(request.status.lower())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status: {request.status}",
            )
    
    config = None
    if request.config:
        config = TenantConfig(
            max_queries_per_hour=request.config.max_queries_per_hour,
            max_documents=request.config.max_documents,
            max_policies=request.config.max_policies,
            enable_escalation=request.config.enable_escalation,
            enable_time_decay=request.config.enable_time_decay,
            enable_audit_export=request.config.enable_audit_export,
            min_confidence_override=request.config.min_confidence_override,
            high_risk_confidence_override=request.config.high_risk_confidence_override,
        )
    
    tenant = manager.update_tenant(
        tenant_id=tenant_id,
        name=request.name,
        status=status_enum,
        config=config,
        metadata=request.metadata,
    )
    
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found",
        )
    
    return {
        "success": True,
        "tenant": tenant.to_dict(),
    }


@router.post("/{tenant_id}/suspend", response_model=dict[str, Any])
async def suspend_tenant(
    tenant_id: str,
    reason: str = Query("Suspended by admin"),
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: TenantManager = Depends(get_tenant_mgr),
):
    """Suspend a tenant."""
    if tenant_id == "default":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot suspend the default tenant",
        )
    
    tenant = manager.suspend_tenant(tenant_id, reason)
    
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found",
        )
    
    return {
        "success": True,
        "message": "Tenant suspended",
        "tenant": tenant.to_dict(),
    }


@router.delete("/{tenant_id}", response_model=dict[str, Any])
async def delete_tenant(
    tenant_id: str,
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: TenantManager = Depends(get_tenant_mgr),
):
    """
    Delete a tenant.
    
    Warning: This is permanent and cannot be undone.
    """
    if tenant_id == "default":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete the default tenant",
        )
    
    success = manager.delete_tenant(tenant_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found",
        )
    
    return {
        "success": True,
        "message": "Tenant deleted",
    }
