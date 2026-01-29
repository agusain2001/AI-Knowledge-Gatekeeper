"""
AI Knowledge Gatekeeper - Audit Routes

Audit log viewing endpoints.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import TokenData, Permission, require_permission
from app.logging_config import get_logger
from app.models.database import get_db
from app.models.models import AuditLog
from app.schemas.responses import AuditLogResponse, AuditLogListResponse

logger = get_logger("routes.audit")

router = APIRouter(prefix="/api/v1/audit", tags=["Audit"])


@router.get(
    "",
    response_model=AuditLogListResponse,
    summary="List audit logs",
    description="Query audit logs with optional filters."
)
async def list_audit_logs(
    user: Annotated[TokenData, Depends(require_permission(Permission.VIEW_AUDIT))],
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: str | None = Query(None, description="Filter by user ID"),
    response_type: str | None = Query(None, description="Filter by response type"),
    risk_level: str | None = Query(None, description="Filter by risk level"),
    category: str | None = Query(None, description="Filter by query category"),
    policy_decision: str | None = Query(None, description="Filter by policy decision"),
    start_date: datetime | None = Query(None, description="Start date filter"),
    end_date: datetime | None = Query(None, description="End date filter"),
    limit: int = Query(50, ge=1, le=500, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Result offset"),
) -> AuditLogListResponse:
    """List audit logs with filtering and pagination."""
    
    # Build query
    query = select(AuditLog)
    
    # Apply filters
    if user_id:
        query = query.where(AuditLog.user_id == user_id)
    
    if response_type:
        query = query.where(AuditLog.response_type == response_type)
    
    if risk_level:
        query = query.where(AuditLog.risk_level == risk_level)
    
    if category:
        query = query.where(AuditLog.query_category == category)
    
    if policy_decision:
        query = query.where(AuditLog.policy_decision == policy_decision)
    
    if start_date:
        query = query.where(AuditLog.timestamp >= start_date)
    
    if end_date:
        query = query.where(AuditLog.timestamp <= end_date)
    
    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0
    
    # Order and paginate
    query = query.order_by(desc(AuditLog.timestamp))
    query = query.limit(limit).offset(offset)
    
    result = await db.execute(query)
    logs = result.scalars().all()
    
    return AuditLogListResponse(
        logs=[AuditLogResponse.model_validate(log) for log in logs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/stats",
    summary="Get audit statistics",
    description="Get aggregated statistics from audit logs."
)
async def get_audit_stats(
    user: Annotated[TokenData, Depends(require_permission(Permission.VIEW_AUDIT))],
    db: Annotated[AsyncSession, Depends(get_db)],
    days: int = Query(7, ge=1, le=365, description="Number of days to analyze"),
) -> dict:
    """Get audit statistics for the specified period."""
    
    # Calculate date range
    from datetime import timedelta, timezone
    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=days)
    
    # Total queries
    total_query = select(func.count()).select_from(AuditLog).where(
        AuditLog.timestamp >= start_date
    )
    total_result = await db.execute(total_query)
    total_queries = total_result.scalar() or 0
    
    # Queries by response type
    response_type_query = select(
        AuditLog.response_type,
        func.count().label("count")
    ).where(
        AuditLog.timestamp >= start_date
    ).group_by(AuditLog.response_type)
    
    response_result = await db.execute(response_type_query)
    by_response_type = {row[0]: row[1] for row in response_result.all()}
    
    # Queries by risk level
    risk_level_query = select(
        AuditLog.risk_level,
        func.count().label("count")
    ).where(
        AuditLog.timestamp >= start_date
    ).group_by(AuditLog.risk_level)
    
    risk_result = await db.execute(risk_level_query)
    by_risk_level = {row[0]: row[1] for row in risk_result.all()}
    
    # Average confidence score
    confidence_query = select(func.avg(AuditLog.confidence_score)).where(
        AuditLog.timestamp >= start_date,
        AuditLog.confidence_score.isnot(None),
    )
    confidence_result = await db.execute(confidence_query)
    avg_confidence = confidence_result.scalar() or 0.0
    
    # Average processing time
    time_query = select(func.avg(AuditLog.processing_time_ms)).where(
        AuditLog.timestamp >= start_date
    )
    time_result = await db.execute(time_query)
    avg_processing_time = time_result.scalar() or 0.0
    
    # Refusal rate
    refusal_count = by_response_type.get("REFUSAL", 0)
    refusal_rate = (refusal_count / total_queries * 100) if total_queries > 0 else 0
    
    return {
        "period_days": days,
        "total_queries": total_queries,
        "by_response_type": by_response_type,
        "by_risk_level": by_risk_level,
        "average_confidence": round(avg_confidence, 3),
        "average_processing_time_ms": round(avg_processing_time, 2),
        "refusal_rate_percent": round(refusal_rate, 2),
    }
