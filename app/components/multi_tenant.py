"""
AI Knowledge Gatekeeper - Multi-Tenant Module

Provides tenant isolation for policies, documents, and audit logs.
Each tenant has their own policy set and access controls.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from app.logging_config import get_logger

logger = get_logger("multi_tenant")


class TenantStatus(str, Enum):
    """Tenant account status."""
    ACTIVE = "active"
    SUSPENDED = "suspended"
    TRIAL = "trial"
    EXPIRED = "expired"


@dataclass
class TenantConfig:
    """Tenant-specific configuration."""
    max_queries_per_hour: int = 1000
    max_documents: int = 10000
    max_policies: int = 100
    allowed_categories: list[str] = field(default_factory=list)
    blocked_categories: list[str] = field(default_factory=list)
    custom_system_prompt: str | None = None
    
    # Feature flags
    enable_escalation: bool = True
    enable_time_decay: bool = True
    enable_audit_export: bool = True
    
    # Confidence overrides
    min_confidence_override: float | None = None
    high_risk_confidence_override: float | None = None


@dataclass
class Tenant:
    """A tenant in the multi-tenant system."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    slug: str = ""  # URL-friendly identifier
    
    # Status
    status: TenantStatus = TenantStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    # Configuration
    config: TenantConfig = field(default_factory=TenantConfig)
    
    # Usage tracking
    query_count: int = 0
    document_count: int = 0
    policy_count: int = 0
    
    # Metadata
    metadata: dict[str, Any] = field(default_factory=dict)
    
    def is_active(self) -> bool:
        """Check if tenant is active."""
        return self.status in [TenantStatus.ACTIVE, TenantStatus.TRIAL]
    
    def can_query(self) -> bool:
        """Check if tenant can make queries."""
        return self.is_active()
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "config": {
                "max_queries_per_hour": self.config.max_queries_per_hour,
                "max_documents": self.config.max_documents,
                "max_policies": self.config.max_policies,
                "enable_escalation": self.config.enable_escalation,
                "enable_time_decay": self.config.enable_time_decay,
                "enable_audit_export": self.config.enable_audit_export,
            },
            "usage": {
                "query_count": self.query_count,
                "document_count": self.document_count,
                "policy_count": self.policy_count,
            },
            "metadata": self.metadata,
        }


@dataclass
class TenantContext:
    """Current tenant context for request processing."""
    tenant_id: str
    tenant_name: str
    config: TenantConfig
    user_id: str
    user_roles: list[str]


class TenantManager:
    """
    Manages multi-tenant isolation.
    
    Provides tenant CRUD operations and context management
    for request-scoped tenant isolation.
    """
    
    def __init__(self):
        """Initialize the tenant manager."""
        self._tenants: dict[str, Tenant] = {}
        self._slugs: dict[str, str] = {}  # slug -> tenant_id mapping
        
        # Create default tenant
        self._create_default_tenant()
        
        logger.info("Multi-tenant manager initialized")
    
    def _create_default_tenant(self) -> None:
        """Create the default tenant for backward compatibility."""
        default = Tenant(
            id="default",
            name="Default Tenant",
            slug="default",
            status=TenantStatus.ACTIVE,
            config=TenantConfig(),
        )
        self._tenants["default"] = default
        self._slugs["default"] = "default"
        
        logger.info("Default tenant created")
    
    def create_tenant(
        self,
        name: str,
        slug: str,
        config: TenantConfig | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Tenant:
        """
        Create a new tenant.
        
        Args:
            name: Human-readable tenant name
            slug: URL-friendly identifier (must be unique)
            config: Tenant configuration
            metadata: Additional metadata
            
        Returns:
            The created tenant
            
        Raises:
            ValueError: If slug is already taken
        """
        # Validate slug uniqueness
        if slug in self._slugs:
            raise ValueError(f"Slug '{slug}' is already in use")
        
        tenant = Tenant(
            name=name,
            slug=slug,
            status=TenantStatus.ACTIVE,
            config=config or TenantConfig(),
            metadata=metadata or {},
        )
        
        self._tenants[tenant.id] = tenant
        self._slugs[slug] = tenant.id
        
        logger.info(
            "Tenant created",
            tenant_id=tenant.id,
            name=name,
            slug=slug,
        )
        
        return tenant
    
    def get_tenant(self, tenant_id: str) -> Tenant | None:
        """Get a tenant by ID."""
        return self._tenants.get(tenant_id)
    
    def get_tenant_by_slug(self, slug: str) -> Tenant | None:
        """Get a tenant by slug."""
        tenant_id = self._slugs.get(slug)
        if tenant_id:
            return self._tenants.get(tenant_id)
        return None
    
    def list_tenants(
        self,
        status: TenantStatus | None = None,
    ) -> list[Tenant]:
        """
        List all tenants.
        
        Args:
            status: Filter by status
            
        Returns:
            List of tenants
        """
        tenants = list(self._tenants.values())
        
        if status:
            tenants = [t for t in tenants if t.status == status]
        
        return sorted(tenants, key=lambda t: t.name)
    
    def update_tenant(
        self,
        tenant_id: str,
        name: str | None = None,
        status: TenantStatus | None = None,
        config: TenantConfig | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Tenant | None:
        """
        Update a tenant.
        
        Args:
            tenant_id: ID of tenant to update
            name: New name
            status: New status
            config: New configuration
            metadata: New metadata
            
        Returns:
            Updated tenant or None if not found
        """
        tenant = self._tenants.get(tenant_id)
        
        if not tenant:
            return None
        
        if name is not None:
            tenant.name = name
        
        if status is not None:
            tenant.status = status
        
        if config is not None:
            tenant.config = config
        
        if metadata is not None:
            tenant.metadata = metadata
        
        tenant.updated_at = datetime.now(timezone.utc)
        
        logger.info(
            "Tenant updated",
            tenant_id=tenant_id,
        )
        
        return tenant
    
    def suspend_tenant(self, tenant_id: str, reason: str = "") -> Tenant | None:
        """Suspend a tenant."""
        tenant = self._tenants.get(tenant_id)
        
        if not tenant:
            return None
        
        tenant.status = TenantStatus.SUSPENDED
        tenant.metadata["suspension_reason"] = reason
        tenant.updated_at = datetime.now(timezone.utc)
        
        logger.warning(
            "Tenant suspended",
            tenant_id=tenant_id,
            reason=reason,
        )
        
        return tenant
    
    def delete_tenant(self, tenant_id: str) -> bool:
        """
        Delete a tenant.
        
        Note: This is a soft delete in production.
        """
        if tenant_id == "default":
            return False  # Cannot delete default tenant
        
        tenant = self._tenants.get(tenant_id)
        
        if not tenant:
            return False
        
        del self._tenants[tenant_id]
        if tenant.slug in self._slugs:
            del self._slugs[tenant.slug]
        
        logger.info(
            "Tenant deleted",
            tenant_id=tenant_id,
        )
        
        return True
    
    def get_context(
        self,
        tenant_id: str,
        user_id: str,
        user_roles: list[str],
    ) -> TenantContext | None:
        """
        Get tenant context for a request.
        
        This is used to scope operations to a specific tenant.
        """
        tenant = self._tenants.get(tenant_id)
        
        if not tenant or not tenant.is_active():
            return None
        
        return TenantContext(
            tenant_id=tenant.id,
            tenant_name=tenant.name,
            config=tenant.config,
            user_id=user_id,
            user_roles=user_roles,
        )
    
    def increment_usage(
        self,
        tenant_id: str,
        queries: int = 0,
        documents: int = 0,
        policies: int = 0,
    ) -> None:
        """Increment usage counters for a tenant."""
        tenant = self._tenants.get(tenant_id)
        
        if tenant:
            tenant.query_count += queries
            tenant.document_count += documents
            tenant.policy_count += policies
    
    def get_stats(self) -> dict[str, Any]:
        """Get multi-tenant statistics."""
        total = len(self._tenants)
        active = len([t for t in self._tenants.values() if t.is_active()])
        suspended = len([
            t for t in self._tenants.values()
            if t.status == TenantStatus.SUSPENDED
        ])
        
        total_queries = sum(t.query_count for t in self._tenants.values())
        total_documents = sum(t.document_count for t in self._tenants.values())
        
        return {
            "total_tenants": total,
            "active_tenants": active,
            "suspended_tenants": suspended,
            "total_queries": total_queries,
            "total_documents": total_documents,
        }


# Singleton instance
_tenant_manager: TenantManager | None = None


def get_tenant_manager() -> TenantManager:
    """Get or create the tenant manager singleton."""
    global _tenant_manager
    
    if _tenant_manager is None:
        _tenant_manager = TenantManager()
    
    return _tenant_manager
