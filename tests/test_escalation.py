"""
Tests for Escalation Manager component.
"""

import pytest
from datetime import datetime, timezone, timedelta

from app.components.escalation import (
    EscalationManager,
    EscalationRequest,
    EscalationResolution,
    EscalationStatus,
    EscalationPriority,
)


class TestEscalationManager:
    """Test suite for EscalationManager."""
    
    @pytest.fixture
    def manager(self):
        """Create an EscalationManager instance."""
        return EscalationManager(expiry_hours=24)
    
    # ==========================================================================
    # Creation Tests
    # ==========================================================================
    
    def test_create_escalation(self, manager):
        """Test creating an escalation request."""
        escalation = manager.create_escalation(
            query="What is the secret project status?",
            query_id="query-123",
            user_id="user-456",
            category="sensitive",
            risk_level="HIGH",
            policy_name="secret_project_policy",
            escalation_reason="Query mentions secret project",
            priority=EscalationPriority.HIGH,
        )
        
        assert escalation.id is not None
        assert escalation.query == "What is the secret project status?"
        assert escalation.status == EscalationStatus.PENDING
        assert escalation.priority == EscalationPriority.HIGH
        assert escalation.expires_at is not None
    
    def test_escalation_has_expiry(self, manager):
        """Test that escalations have proper expiry times."""
        escalation = manager.create_escalation(
            query="Test query",
            query_id="test",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
        )
        
        # Should expire in ~24 hours
        time_until_expiry = escalation.expires_at - escalation.created_at
        assert 23 <= time_until_expiry.total_seconds() / 3600 <= 25
    
    # ==========================================================================
    # Retrieval Tests
    # ==========================================================================
    
    def test_get_escalation(self, manager):
        """Test retrieving an escalation by ID."""
        escalation = manager.create_escalation(
            query="Test",
            query_id="test",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
        )
        
        retrieved = manager.get_escalation(escalation.id)
        
        assert retrieved is not None
        assert retrieved.id == escalation.id
    
    def test_get_pending_escalations(self, manager):
        """Test listing pending escalations."""
        # Create multiple escalations with different priorities
        manager.create_escalation(
            query="Low priority",
            query_id="low",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
            priority=EscalationPriority.LOW,
        )
        
        manager.create_escalation(
            query="Critical priority",
            query_id="critical",
            user_id="user",
            category="sensitive",
            risk_level="CRITICAL",
            policy_name="test",
            escalation_reason="Test",
            priority=EscalationPriority.CRITICAL,
        )
        
        pending = manager.get_pending_escalations()
        
        assert len(pending) == 2
        # Critical should come first
        assert pending[0].priority == EscalationPriority.CRITICAL
    
    def test_filter_by_priority(self, manager):
        """Test filtering escalations by priority."""
        manager.create_escalation(
            query="Low",
            query_id="low",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
            priority=EscalationPriority.LOW,
        )
        
        manager.create_escalation(
            query="High",
            query_id="high",
            user_id="user",
            category="sensitive",
            risk_level="HIGH",
            policy_name="test",
            escalation_reason="Test",
            priority=EscalationPriority.HIGH,
        )
        
        high_only = manager.get_pending_escalations(priority=EscalationPriority.HIGH)
        
        assert len(high_only) == 1
        assert high_only[0].query == "High"
    
    # ==========================================================================
    # Claiming Tests
    # ==========================================================================
    
    def test_claim_escalation(self, manager):
        """Test claiming an escalation for review."""
        escalation = manager.create_escalation(
            query="Test",
            query_id="test",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
        )
        
        claimed = manager.claim_escalation(
            escalation_id=escalation.id,
            reviewer_id="reviewer-123",
        )
        
        assert claimed is not None
        assert claimed.status == EscalationStatus.IN_REVIEW
        assert claimed.reviewer_id == "reviewer-123"
    
    def test_cannot_claim_already_claimed(self, manager):
        """Test that claimed escalations cannot be claimed again."""
        escalation = manager.create_escalation(
            query="Test",
            query_id="test",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
        )
        
        # First claim succeeds
        manager.claim_escalation(escalation.id, "reviewer-1")
        
        # Second claim fails
        result = manager.claim_escalation(escalation.id, "reviewer-2")
        
        assert result is None
    
    # ==========================================================================
    # Resolution Tests
    # ==========================================================================
    
    def test_approve_escalation(self, manager):
        """Test approving an escalation."""
        escalation = manager.create_escalation(
            query="What is the budget?",
            query_id="test",
            user_id="user",
            category="financial",
            risk_level="HIGH",
            policy_name="financial_policy",
            escalation_reason="Financial query",
        )
        
        resolution = EscalationResolution(
            request_id=escalation.id,
            status=EscalationStatus.APPROVED,
            reviewer_id="admin-123",
            review_notes="Verified user has access",
            approved_answer="The Q4 budget is $1.5M",
        )
        
        resolved = manager.resolve_escalation(resolution)
        
        assert resolved is not None
        assert resolved.status == EscalationStatus.APPROVED
        assert resolved.approved_answer == "The Q4 budget is $1.5M"
    
    def test_reject_escalation(self, manager):
        """Test rejecting an escalation."""
        escalation = manager.create_escalation(
            query="Tell me everyone's salary",
            query_id="test",
            user_id="user",
            category="sensitive",
            risk_level="CRITICAL",
            policy_name="personal_data_policy",
            escalation_reason="PII request",
        )
        
        resolution = EscalationResolution(
            request_id=escalation.id,
            status=EscalationStatus.REJECTED,
            reviewer_id="admin-123",
            review_notes="PII request - cannot disclose",
            rejection_reason="This information cannot be shared",
        )
        
        resolved = manager.resolve_escalation(resolution)
        
        assert resolved is not None
        assert resolved.status == EscalationStatus.REJECTED
        assert resolved.rejection_reason == "This information cannot be shared"
    
    # ==========================================================================
    # Cancellation Tests
    # ==========================================================================
    
    def test_cancel_escalation(self, manager):
        """Test cancelling an escalation."""
        escalation = manager.create_escalation(
            query="Test",
            query_id="test",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
        )
        
        cancelled = manager.cancel_escalation(
            escalation_id=escalation.id,
            reason="User cancelled",
        )
        
        assert cancelled is not None
        assert cancelled.status == EscalationStatus.CANCELLED
    
    # ==========================================================================
    # History Tests
    # ==========================================================================
    
    def test_get_history(self, manager):
        """Test getting escalation history."""
        # Create and resolve an escalation
        escalation = manager.create_escalation(
            query="Test",
            query_id="test",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
        )
        
        resolution = EscalationResolution(
            request_id=escalation.id,
            status=EscalationStatus.APPROVED,
            reviewer_id="admin",
            approved_answer="Answer",
        )
        
        manager.resolve_escalation(resolution)
        
        history = manager.get_history()
        
        assert len(history) == 1
        assert history[0].status == EscalationStatus.APPROVED
    
    # ==========================================================================
    # Statistics Tests
    # ==========================================================================
    
    def test_get_stats(self, manager):
        """Test getting escalation statistics."""
        # Create a pending escalation
        manager.create_escalation(
            query="Pending",
            query_id="pending",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
        )
        
        # Create and resolve another
        escalation = manager.create_escalation(
            query="Resolved",
            query_id="resolved",
            user_id="user",
            category="general",
            risk_level="LOW",
            policy_name="test",
            escalation_reason="Test",
        )
        
        resolution = EscalationResolution(
            request_id=escalation.id,
            status=EscalationStatus.APPROVED,
            reviewer_id="admin",
            approved_answer="Done",
        )
        manager.resolve_escalation(resolution)
        
        stats = manager.get_stats()
        
        assert stats["pending"] == 1
        assert stats["total_resolved"] == 1
        assert "approved" in stats["by_status"]
