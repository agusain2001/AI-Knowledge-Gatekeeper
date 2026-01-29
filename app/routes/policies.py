"""
AI Knowledge Gatekeeper - Policy Routes

Policy management endpoints.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import TokenData, Permission, require_permission
from app.components.policy_engine import PolicyEngine
from app.logging_config import get_logger
from app.models.database import get_db
from app.models.models import PolicyRule as PolicyRuleModel
from app.schemas.requests import PolicyCreateRequest
from app.schemas.responses import PolicyResponse, PolicyListResponse

logger = get_logger("routes.policies")

router = APIRouter(prefix="/api/v1/policies", tags=["Policies"])


@router.get(
    "",
    response_model=PolicyListResponse,
    summary="List all policies",
    description="List all active policy rules including built-in defaults."
)
async def list_policies(
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_POLICIES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PolicyListResponse:
    """List all policy rules."""
    
    # Get database policies
    result = await db.execute(
        select(PolicyRuleModel).where(PolicyRuleModel.is_active == True)
        .order_by(PolicyRuleModel.priority)
    )
    db_policies = result.scalars().all()
    
    return PolicyListResponse(
        policies=[PolicyResponse.model_validate(p) for p in db_policies],
        total=len(db_policies),
    )


@router.get(
    "/defaults",
    summary="List default policies",
    description="List the built-in default policy rules."
)
async def list_default_policies(
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_POLICIES))],
) -> list[dict[str, Any]]:
    """List built-in default policies."""
    
    engine = PolicyEngine()
    return engine.list_policies()


@router.post(
    "",
    response_model=PolicyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new policy",
    description="Create a new custom policy rule."
)
async def create_policy(
    request: PolicyCreateRequest,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_POLICIES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PolicyResponse:
    """Create a new policy rule."""
    
    logger.info(
        "Creating policy",
        name=request.name,
        category=request.category,
        user_id=user.user_id,
    )
    
    # Check for duplicate name
    existing = await db.execute(
        select(PolicyRuleModel).where(PolicyRuleModel.name == request.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Policy with name '{request.name}' already exists"
        )
    
    policy = PolicyRuleModel(
        name=request.name,
        description=request.description,
        category=request.category,
        rules=request.rules,
        priority=request.priority,
        is_active=request.is_active,
    )
    
    db.add(policy)
    await db.flush()
    await db.refresh(policy)
    
    logger.info(
        "Policy created",
        policy_id=str(policy.id),
        name=policy.name,
    )
    
    return PolicyResponse.model_validate(policy)


@router.get(
    "/{policy_id}",
    response_model=PolicyResponse,
    summary="Get a policy",
    description="Get a specific policy rule by ID."
)
async def get_policy(
    policy_id: UUID,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_POLICIES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PolicyResponse:
    """Get a policy by ID."""
    
    result = await db.execute(
        select(PolicyRuleModel).where(PolicyRuleModel.id == policy_id)
    )
    policy = result.scalar_one_or_none()
    
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy {policy_id} not found"
        )
    
    return PolicyResponse.model_validate(policy)


@router.patch(
    "/{policy_id}",
    response_model=PolicyResponse,
    summary="Update a policy",
    description="Update an existing policy rule."
)
async def update_policy(
    policy_id: UUID,
    request: PolicyCreateRequest,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_POLICIES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PolicyResponse:
    """Update a policy rule."""
    
    result = await db.execute(
        select(PolicyRuleModel).where(PolicyRuleModel.id == policy_id)
    )
    policy = result.scalar_one_or_none()
    
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy {policy_id} not found"
        )
    
    # Update fields
    policy.name = request.name
    policy.description = request.description
    policy.category = request.category
    policy.rules = request.rules
    policy.priority = request.priority
    policy.is_active = request.is_active
    
    await db.flush()
    await db.refresh(policy)
    
    logger.info(
        "Policy updated",
        policy_id=str(policy.id),
    )
    
    return PolicyResponse.model_validate(policy)


@router.delete(
    "/{policy_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a policy",
    description="Delete a policy rule."
)
async def delete_policy(
    policy_id: UUID,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_POLICIES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a policy rule."""
    
    result = await db.execute(
        select(PolicyRuleModel).where(PolicyRuleModel.id == policy_id)
    )
    policy = result.scalar_one_or_none()
    
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy {policy_id} not found"
        )
    
    await db.delete(policy)
    await db.flush()
    
    logger.info(
        "Policy deleted",
        policy_id=str(policy_id),
    )


@router.post(
    "/{policy_id}/toggle",
    response_model=PolicyResponse,
    summary="Toggle policy active status",
    description="Enable or disable a policy rule."
)
async def toggle_policy(
    policy_id: UUID,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_POLICIES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PolicyResponse:
    """Toggle a policy's active status."""
    
    result = await db.execute(
        select(PolicyRuleModel).where(PolicyRuleModel.id == policy_id)
    )
    policy = result.scalar_one_or_none()
    
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy {policy_id} not found"
        )
    
    policy.is_active = not policy.is_active
    await db.flush()
    await db.refresh(policy)
    
    logger.info(
        "Policy toggled",
        policy_id=str(policy.id),
        is_active=policy.is_active,
    )
    
    return PolicyResponse.model_validate(policy)
