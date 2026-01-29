"""
Tests for Multi-Tenant Manager component.
"""

import pytest

from app.components.multi_tenant import (
    TenantManager,
    Tenant,
    TenantConfig,
    TenantStatus,
)


class TestTenantManager:
    """Test suite for TenantManager."""
    
    @pytest.fixture
    def manager(self):
        """Create a TenantManager instance."""
        return TenantManager()
    
    # ==========================================================================
    # Default Tenant Tests
    # ==========================================================================
    
    def test_default_tenant_exists(self, manager):
        """Test that default tenant is created automatically."""
        default = manager.get_tenant("default")
        
        assert default is not None
        assert default.name == "Default Tenant"
        assert default.slug == "default"
        assert default.is_active()
    
    def test_cannot_delete_default_tenant(self, manager):
        """Test that default tenant cannot be deleted."""
        result = manager.delete_tenant("default")
        
        assert result is False
        assert manager.get_tenant("default") is not None
    
    # ==========================================================================
    # Creation Tests
    # ==========================================================================
    
    def test_create_tenant(self, manager):
        """Test creating a new tenant."""
        tenant = manager.create_tenant(
            name="Acme Corp",
            slug="acme-corp",
        )
        
        assert tenant.id is not None
        assert tenant.name == "Acme Corp"
        assert tenant.slug == "acme-corp"
        assert tenant.status == TenantStatus.ACTIVE
    
    def test_create_tenant_with_config(self, manager):
        """Test creating a tenant with custom configuration."""
        config = TenantConfig(
            max_queries_per_hour=500,
            max_documents=5000,
            enable_escalation=False,
        )
        
        tenant = manager.create_tenant(
            name="Small Org",
            slug="small-org",
            config=config,
        )
        
        assert tenant.config.max_queries_per_hour == 500
        assert tenant.config.max_documents == 5000
        assert tenant.config.enable_escalation is False
    
    def test_slug_must_be_unique(self, manager):
        """Test that tenant slugs must be unique."""
        manager.create_tenant(name="First", slug="unique-slug")
        
        with pytest.raises(ValueError):
            manager.create_tenant(name="Second", slug="unique-slug")
    
    # ==========================================================================
    # Retrieval Tests
    # ==========================================================================
    
    def test_get_tenant_by_id(self, manager):
        """Test retrieving a tenant by ID."""
        created = manager.create_tenant(name="Test", slug="test-tenant")
        
        retrieved = manager.get_tenant(created.id)
        
        assert retrieved is not None
        assert retrieved.id == created.id
    
    def test_get_tenant_by_slug(self, manager):
        """Test retrieving a tenant by slug."""
        manager.create_tenant(name="Test", slug="test-by-slug")
        
        retrieved = manager.get_tenant_by_slug("test-by-slug")
        
        assert retrieved is not None
        assert retrieved.slug == "test-by-slug"
    
    def test_list_tenants(self, manager):
        """Test listing all tenants."""
        manager.create_tenant(name="Tenant A", slug="tenant-a")
        manager.create_tenant(name="Tenant B", slug="tenant-b")
        
        tenants = manager.list_tenants()
        
        # Default + 2 created
        assert len(tenants) == 3
    
    def test_filter_by_status(self, manager):
        """Test filtering tenants by status."""
        manager.create_tenant(name="Active", slug="active-1")
        suspended = manager.create_tenant(name="Suspended", slug="suspended-1")
        manager.suspend_tenant(suspended.id)
        
        active_only = manager.list_tenants(status=TenantStatus.ACTIVE)
        suspended_only = manager.list_tenants(status=TenantStatus.SUSPENDED)
        
        assert len(active_only) == 2  # Default + Active
        assert len(suspended_only) == 1
    
    # ==========================================================================
    # Update Tests
    # ==========================================================================
    
    def test_update_tenant(self, manager):
        """Test updating a tenant."""
        tenant = manager.create_tenant(name="Original", slug="update-test")
        
        updated = manager.update_tenant(
            tenant_id=tenant.id,
            name="Updated Name",
        )
        
        assert updated is not None
        assert updated.name == "Updated Name"
        assert updated.slug == "update-test"  # Slug unchanged
    
    def test_update_tenant_status(self, manager):
        """Test updating tenant status."""
        tenant = manager.create_tenant(name="Test", slug="status-test")
        
        updated = manager.update_tenant(
            tenant_id=tenant.id,
            status=TenantStatus.TRIAL,
        )
        
        assert updated.status == TenantStatus.TRIAL
    
    # ==========================================================================
    # Suspension Tests
    # ==========================================================================
    
    def test_suspend_tenant(self, manager):
        """Test suspending a tenant."""
        tenant = manager.create_tenant(name="Test", slug="suspend-test")
        
        suspended = manager.suspend_tenant(
            tenant_id=tenant.id,
            reason="Policy violation",
        )
        
        assert suspended is not None
        assert suspended.status == TenantStatus.SUSPENDED
        assert suspended.metadata.get("suspension_reason") == "Policy violation"
        assert not suspended.is_active()
    
    # ==========================================================================
    # Deletion Tests
    # ==========================================================================
    
    def test_delete_tenant(self, manager):
        """Test deleting a tenant."""
        tenant = manager.create_tenant(name="Delete Me", slug="delete-test")
        
        result = manager.delete_tenant(tenant.id)
        
        assert result is True
        assert manager.get_tenant(tenant.id) is None
    
    def test_delete_nonexistent_tenant(self, manager):
        """Test deleting a tenant that doesn't exist."""
        result = manager.delete_tenant("nonexistent-id")
        
        assert result is False
    
    # ==========================================================================
    # Context Tests
    # ==========================================================================
    
    def test_get_context(self, manager):
        """Test getting tenant context for a request."""
        tenant = manager.create_tenant(name="Test", slug="context-test")
        
        context = manager.get_context(
            tenant_id=tenant.id,
            user_id="user-123",
            user_roles=["admin", "user"],
        )
        
        assert context is not None
        assert context.tenant_id == tenant.id
        assert context.tenant_name == "Test"
        assert context.user_id == "user-123"
        assert context.user_roles == ["admin", "user"]
    
    def test_no_context_for_suspended_tenant(self, manager):
        """Test that suspended tenants don't get context."""
        tenant = manager.create_tenant(name="Test", slug="no-context-test")
        manager.suspend_tenant(tenant.id)
        
        context = manager.get_context(
            tenant_id=tenant.id,
            user_id="user-123",
            user_roles=["user"],
        )
        
        assert context is None
    
    # ==========================================================================
    # Usage Tracking Tests
    # ==========================================================================
    
    def test_increment_usage(self, manager):
        """Test incrementing usage counters."""
        tenant = manager.create_tenant(name="Test", slug="usage-test")
        
        manager.increment_usage(
            tenant_id=tenant.id,
            queries=10,
            documents=5,
        )
        
        updated = manager.get_tenant(tenant.id)
        
        assert updated.query_count == 10
        assert updated.document_count == 5
    
    # ==========================================================================
    # Statistics Tests
    # ==========================================================================
    
    def test_get_stats(self, manager):
        """Test getting tenant statistics."""
        manager.create_tenant(name="Active", slug="stats-active")
        suspended = manager.create_tenant(name="Suspended", slug="stats-suspended")
        manager.suspend_tenant(suspended.id)
        
        manager.increment_usage("default", queries=100, documents=50)
        
        stats = manager.get_stats()
        
        assert stats["total_tenants"] == 3
        assert stats["active_tenants"] == 2
        assert stats["suspended_tenants"] == 1
        assert stats["total_queries"] == 100
        assert stats["total_documents"] == 50
