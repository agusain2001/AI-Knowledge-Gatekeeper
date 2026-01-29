"""
AI Knowledge Gatekeeper - Escalation Routes

API endpoints for human escalation workflow management.
"""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import get_current_user, require_roles, Role, User
from app.components.escalation import (
    get_escalation_manager,
    EscalationManager,
    EscalationRequest,
    EscalationResolution,
    EscalationStatus,
    EscalationPriority,
)
from app.logging_config import get_logger

logger = get_logger("routes.escalation")

router = APIRouter(prefix="/api/v1/escalations", tags=["Escalations"])


# ==============================================================================
# Schemas
# ==============================================================================

from pydantic import BaseModel, Field


class EscalationCreateRequest(BaseModel):
    """Request to create an escalation manually."""
    query: str = Field(..., min_length=1)
    query_id: str = Field(default="manual")
    category: str = Field(default="unknown")
    risk_level: str = Field(default="MEDIUM")
    priority: str = Field(default="medium")
    policy_name: str = Field(default="manual_escalation")
    escalation_reason: str = Field(default="Manual escalation requested")
    preliminary_answer: str | None = None
    confidence_score: float | None = None


class EscalationResolveRequest(BaseModel):
    """Request to resolve an escalation."""
    status: str = Field(..., description="approved or rejected")
    review_notes: str = Field(default="")
    approved_answer: str | None = None
    rejection_reason: str | None = None


class EscalationResponse(BaseModel):
    """Single escalation response."""
    id: str
    query: str
    query_id: str
    user_id: str
    category: str
    risk_level: str
    priority: str
    policy_name: str
    escalation_reason: str
    status: str
    created_at: str
    expires_at: str | None
    reviewer_id: str | None
    review_notes: str | None
    approved_answer: str | None
    rejection_reason: str | None


class EscalationListResponse(BaseModel):
    """List of escalations response."""
    escalations: list[dict[str, Any]]
    total: int


class EscalationStatsResponse(BaseModel):
    """Escalation statistics response."""
    pending: int
    in_review: int
    total_resolved: int
    by_status: dict[str, int]


# ==============================================================================
# Dependencies
# ==============================================================================

def get_escalation_mgr() -> EscalationManager:
    """Get the escalation manager."""
    return get_escalation_manager()


# ==============================================================================
# Endpoints
# ==============================================================================

@router.get("", response_model=EscalationListResponse)
async def list_escalations(
    status: str | None = Query(None, description="Filter by status"),
    priority: str | None = Query(None, description="Filter by priority"),
    category: str | None = Query(None, description="Filter by category"),
    current_user: User = Depends(require_roles([Role.ADMIN, Role.AUDITOR])),
    manager: EscalationManager = Depends(get_escalation_mgr),
):
    """
    List pending escalations.
    
    Requires ADMIN or AUDITOR role.
    """
    priority_enum = None
    if priority:
        try:
            priority_enum = EscalationPriority(priority.lower())
        except ValueError:
            pass
    
    escalations = manager.get_pending_escalations(
        priority=priority_enum,
        category=category,
    )
    
    return EscalationListResponse(
        escalations=[e.to_dict() for e in escalations],
        total=len(escalations),
    )


@router.get("/history", response_model=EscalationListResponse)
async def get_escalation_history(
    limit: int = Query(100, ge=1, le=500),
    status: str | None = Query(None),
    current_user: User = Depends(require_roles([Role.ADMIN, Role.AUDITOR])),
    manager: EscalationManager = Depends(get_escalation_mgr),
):
    """
    Get escalation history.
    
    Returns resolved, rejected, expired, and cancelled escalations.
    """
    status_enum = None
    if status:
        try:
            status_enum = EscalationStatus(status.lower())
        except ValueError:
            pass
    
    history = manager.get_history(limit=limit, status=status_enum)
    
    return EscalationListResponse(
        escalations=[e.to_dict() for e in history],
        total=len(history),
    )


@router.get("/stats", response_model=EscalationStatsResponse)
async def get_escalation_stats(
    current_user: User = Depends(require_roles([Role.ADMIN, Role.AUDITOR])),
    manager: EscalationManager = Depends(get_escalation_mgr),
):
    """Get escalation statistics."""
    stats = manager.get_stats()
    return EscalationStatsResponse(**stats)


@router.post("", response_model=dict[str, Any])
async def create_escalation(
    request: EscalationCreateRequest,
    current_user: User = Depends(get_current_user),
    manager: EscalationManager = Depends(get_escalation_mgr),
):
    """
    Create a manual escalation request.
    
    This allows users to explicitly request human review.
    """
    try:
        priority = EscalationPriority(request.priority.lower())
    except ValueError:
        priority = EscalationPriority.MEDIUM
    
    escalation = manager.create_escalation(
        query=request.query,
        query_id=request.query_id,
        user_id=current_user.user_id,
        category=request.category,
        risk_level=request.risk_level,
        priority=priority,
        policy_name=request.policy_name,
        escalation_reason=request.escalation_reason,
        preliminary_answer=request.preliminary_answer,
        confidence_score=request.confidence_score,
    )
    
    return {
        "success": True,
        "escalation_id": escalation.id,
        "message": "Escalation created successfully",
        "expires_at": escalation.expires_at.isoformat() if escalation.expires_at else None,
    }


@router.get("/{escalation_id}", response_model=dict[str, Any])
async def get_escalation(
    escalation_id: str,
    current_user: User = Depends(require_roles([Role.ADMIN, Role.AUDITOR])),
    manager: EscalationManager = Depends(get_escalation_mgr),
):
    """Get a specific escalation."""
    escalation = manager.get_escalation(escalation_id)
    
    if not escalation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Escalation not found",
        )
    
    return escalation.to_dict()


@router.post("/{escalation_id}/claim", response_model=dict[str, Any])
async def claim_escalation(
    escalation_id: str,
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: EscalationManager = Depends(get_escalation_mgr),
):
    """
    Claim an escalation for review.
    
    Only ADMIN users can claim and review escalations.
    """
    escalation = manager.claim_escalation(
        escalation_id=escalation_id,
        reviewer_id=current_user.user_id,
    )
    
    if not escalation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot claim escalation - not found, already claimed, or expired",
        )
    
    return {
        "success": True,
        "message": "Escalation claimed successfully",
        "escalation": escalation.to_dict(),
    }


@router.post("/{escalation_id}/resolve", response_model=dict[str, Any])
async def resolve_escalation(
    escalation_id: str,
    request: EscalationResolveRequest,
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: EscalationManager = Depends(get_escalation_mgr),
):
    """
    Resolve an escalation.
    
    Status must be either 'approved' or 'rejected'.
    """
    try:
        status_enum = EscalationStatus(request.status.lower())
        if status_enum not in [EscalationStatus.APPROVED, EscalationStatus.REJECTED]:
            raise ValueError()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Status must be 'approved' or 'rejected'",
        )
    
    resolution = EscalationResolution(
        request_id=escalation_id,
        status=status_enum,
        reviewer_id=current_user.user_id,
        review_notes=request.review_notes,
        approved_answer=request.approved_answer,
        rejection_reason=request.rejection_reason,
    )
    
    escalation = manager.resolve_escalation(resolution)
    
    if not escalation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot resolve escalation - not found or not in reviewable state",
        )
    
    return {
        "success": True,
        "message": f"Escalation {request.status}",
        "escalation": escalation.to_dict(),
    }


@router.post("/{escalation_id}/cancel", response_model=dict[str, Any])
async def cancel_escalation(
    escalation_id: str,
    reason: str = Query("Cancelled by user"),
    current_user: User = Depends(require_roles([Role.ADMIN])),
    manager: EscalationManager = Depends(get_escalation_mgr),
):
    """Cancel an escalation."""
    escalation = manager.cancel_escalation(
        escalation_id=escalation_id,
        reason=reason,
    )
    
    if not escalation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Escalation not found",
        )
    
    return {
        "success": True,
        "message": "Escalation cancelled",
        "escalation": escalation.to_dict(),
    }
