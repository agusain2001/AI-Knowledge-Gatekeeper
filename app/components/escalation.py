"""
AI Knowledge Gatekeeper - Human Escalation Module

Manages the human escalation workflow for queries that require
manual review before being answered.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Any

from app.config import settings
from app.logging_config import get_logger

logger = get_logger("escalation")


class EscalationStatus(str, Enum):
    """Status of an escalation request."""
    PENDING = "pending"        # Awaiting human review
    IN_REVIEW = "in_review"    # Currently being reviewed
    APPROVED = "approved"      # Approved to answer
    REJECTED = "rejected"      # Rejected - cannot answer
    EXPIRED = "expired"        # Review window expired
    CANCELLED = "cancelled"    # Cancelled by system/user


class EscalationPriority(str, Enum):
    """Priority level for escalation."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class EscalationRequest:
    """A request for human review."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    query: str = ""
    query_id: str = ""
    user_id: str = ""
    
    # Classification
    category: str = ""
    risk_level: str = ""
    priority: EscalationPriority = EscalationPriority.MEDIUM
    
    # Policy info
    policy_name: str = ""
    escalation_reason: str = ""
    
    # Context
    detected_intents: list[str] = field(default_factory=list)
    matched_sources: list[str] = field(default_factory=list)
    preliminary_answer: str | None = None
    confidence_score: float | None = None
    
    # Status tracking
    status: EscalationStatus = EscalationStatus.PENDING
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime | None = None
    
    # Review info
    reviewer_id: str | None = None
    review_notes: str | None = None
    reviewed_at: datetime | None = None
    
    # Resolution
    approved_answer: str | None = None
    rejection_reason: str | None = None
    
    def __post_init__(self):
        if self.expires_at is None:
            # Default 24-hour expiry
            self.expires_at = self.created_at + timedelta(hours=24)
    
    def is_expired(self) -> bool:
        """Check if the escalation has expired."""
        return datetime.now(timezone.utc) > self.expires_at
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "query": self.query,
            "query_id": self.query_id,
            "user_id": self.user_id,
            "category": self.category,
            "risk_level": self.risk_level,
            "priority": self.priority.value,
            "policy_name": self.policy_name,
            "escalation_reason": self.escalation_reason,
            "detected_intents": self.detected_intents,
            "matched_sources": self.matched_sources,
            "preliminary_answer": self.preliminary_answer,
            "confidence_score": self.confidence_score,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "reviewer_id": self.reviewer_id,
            "review_notes": self.review_notes,
            "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
            "approved_answer": self.approved_answer,
            "rejection_reason": self.rejection_reason,
        }


@dataclass
class EscalationResolution:
    """Resolution of an escalation request."""
    request_id: str
    status: EscalationStatus
    reviewer_id: str
    review_notes: str = ""
    approved_answer: str | None = None
    rejection_reason: str | None = None


class EscalationManager:
    """
    Manages human escalation workflow.
    
    Handles creation, tracking, and resolution of escalation requests
    for queries that require human review.
    """
    
    def __init__(self, expiry_hours: int = 24):
        """
        Initialize the escalation manager.
        
        Args:
            expiry_hours: Hours before an escalation expires
        """
        self.expiry_hours = expiry_hours
        self._pending: dict[str, EscalationRequest] = {}
        self._history: list[EscalationRequest] = []
        
        logger.info(
            "Escalation manager initialized",
            expiry_hours=expiry_hours,
        )
    
    def create_escalation(
        self,
        query: str,
        query_id: str,
        user_id: str,
        category: str,
        risk_level: str,
        policy_name: str,
        escalation_reason: str,
        detected_intents: list[str] | None = None,
        matched_sources: list[str] | None = None,
        preliminary_answer: str | None = None,
        confidence_score: float | None = None,
        priority: EscalationPriority = EscalationPriority.MEDIUM,
    ) -> EscalationRequest:
        """
        Create a new escalation request.
        
        Args:
            query: The original query
            query_id: Query identifier
            user_id: User who submitted the query
            category: Query category
            risk_level: Detected risk level
            policy_name: Policy that triggered escalation
            escalation_reason: Why escalation is needed
            detected_intents: Query intents
            matched_sources: Sources that matched (if any)
            preliminary_answer: Draft answer (if available)
            confidence_score: Current confidence score
            priority: Escalation priority
            
        Returns:
            The created escalation request
        """
        request = EscalationRequest(
            query=query,
            query_id=query_id,
            user_id=user_id,
            category=category,
            risk_level=risk_level,
            priority=priority,
            policy_name=policy_name,
            escalation_reason=escalation_reason,
            detected_intents=detected_intents or [],
            matched_sources=matched_sources or [],
            preliminary_answer=preliminary_answer,
            confidence_score=confidence_score,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=self.expiry_hours),
        )
        
        self._pending[request.id] = request
        
        logger.info(
            "Escalation created",
            escalation_id=request.id,
            query_id=query_id,
            priority=priority.value,
            policy=policy_name,
        )
        
        return request
    
    def get_escalation(self, escalation_id: str) -> EscalationRequest | None:
        """Get an escalation by ID."""
        return self._pending.get(escalation_id)
    
    def get_pending_escalations(
        self,
        priority: EscalationPriority | None = None,
        category: str | None = None,
    ) -> list[EscalationRequest]:
        """
        Get all pending escalations.
        
        Args:
            priority: Filter by priority
            category: Filter by category
            
        Returns:
            List of pending escalation requests
        """
        # First, expire any old requests
        self._expire_old_requests()
        
        escalations = [
            e for e in self._pending.values()
            if e.status == EscalationStatus.PENDING
        ]
        
        if priority:
            escalations = [e for e in escalations if e.priority == priority]
        
        if category:
            escalations = [e for e in escalations if e.category == category]
        
        # Sort by priority (critical first) and then by age (oldest first)
        priority_order = {
            EscalationPriority.CRITICAL: 0,
            EscalationPriority.HIGH: 1,
            EscalationPriority.MEDIUM: 2,
            EscalationPriority.LOW: 3,
        }
        
        escalations.sort(
            key=lambda e: (priority_order.get(e.priority, 99), e.created_at)
        )
        
        return escalations
    
    def claim_escalation(
        self,
        escalation_id: str,
        reviewer_id: str,
    ) -> EscalationRequest | None:
        """
        Claim an escalation for review.
        
        Args:
            escalation_id: ID of the escalation to claim
            reviewer_id: ID of the reviewer claiming it
            
        Returns:
            The claimed escalation or None if not available
        """
        request = self._pending.get(escalation_id)
        
        if not request:
            return None
        
        if request.status != EscalationStatus.PENDING:
            return None
        
        if request.is_expired():
            request.status = EscalationStatus.EXPIRED
            return None
        
        request.status = EscalationStatus.IN_REVIEW
        request.reviewer_id = reviewer_id
        request.updated_at = datetime.now(timezone.utc)
        
        logger.info(
            "Escalation claimed",
            escalation_id=escalation_id,
            reviewer_id=reviewer_id,
        )
        
        return request
    
    def resolve_escalation(
        self,
        resolution: EscalationResolution,
    ) -> EscalationRequest | None:
        """
        Resolve an escalation.
        
        Args:
            resolution: The resolution details
            
        Returns:
            The resolved escalation or None if not found
        """
        request = self._pending.get(resolution.request_id)
        
        if not request:
            return None
        
        if request.status not in [EscalationStatus.PENDING, EscalationStatus.IN_REVIEW]:
            return None
        
        # Update request
        request.status = resolution.status
        request.reviewer_id = resolution.reviewer_id
        request.review_notes = resolution.review_notes
        request.reviewed_at = datetime.now(timezone.utc)
        request.updated_at = datetime.now(timezone.utc)
        
        if resolution.status == EscalationStatus.APPROVED:
            request.approved_answer = resolution.approved_answer
        elif resolution.status == EscalationStatus.REJECTED:
            request.rejection_reason = resolution.rejection_reason
        
        # Move to history
        del self._pending[request.id]
        self._history.append(request)
        
        logger.info(
            "Escalation resolved",
            escalation_id=request.id,
            status=resolution.status.value,
            reviewer_id=resolution.reviewer_id,
        )
        
        return request
    
    def cancel_escalation(
        self,
        escalation_id: str,
        reason: str = "Cancelled",
    ) -> EscalationRequest | None:
        """Cancel an escalation."""
        request = self._pending.get(escalation_id)
        
        if not request:
            return None
        
        request.status = EscalationStatus.CANCELLED
        request.review_notes = reason
        request.updated_at = datetime.now(timezone.utc)
        
        del self._pending[request.id]
        self._history.append(request)
        
        logger.info(
            "Escalation cancelled",
            escalation_id=escalation_id,
            reason=reason,
        )
        
        return request
    
    def get_history(
        self,
        limit: int = 100,
        status: EscalationStatus | None = None,
    ) -> list[EscalationRequest]:
        """Get escalation history."""
        history = self._history.copy()
        
        if status:
            history = [e for e in history if e.status == status]
        
        # Sort by reviewed_at descending
        history.sort(
            key=lambda e: e.reviewed_at or e.updated_at,
            reverse=True
        )
        
        return history[:limit]
    
    def get_stats(self) -> dict[str, Any]:
        """Get escalation statistics."""
        self._expire_old_requests()
        
        pending_count = len([
            e for e in self._pending.values()
            if e.status == EscalationStatus.PENDING
        ])
        
        in_review_count = len([
            e for e in self._pending.values()
            if e.status == EscalationStatus.IN_REVIEW
        ])
        
        status_counts = {}
        for e in self._history:
            status = e.status.value
            status_counts[status] = status_counts.get(status, 0) + 1
        
        return {
            "pending": pending_count,
            "in_review": in_review_count,
            "total_resolved": len(self._history),
            "by_status": status_counts,
        }
    
    def _expire_old_requests(self) -> None:
        """Mark expired requests."""
        now = datetime.now(timezone.utc)
        
        for request in self._pending.values():
            if request.status == EscalationStatus.PENDING and request.is_expired():
                request.status = EscalationStatus.EXPIRED
                request.updated_at = now
                
                logger.info(
                    "Escalation expired",
                    escalation_id=request.id,
                )


# Singleton instance
_escalation_manager: EscalationManager | None = None


def get_escalation_manager() -> EscalationManager:
    """Get or create the escalation manager singleton."""
    global _escalation_manager
    
    if _escalation_manager is None:
        _escalation_manager = EscalationManager()
    
    return _escalation_manager
