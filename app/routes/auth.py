"""
AI Knowledge Gatekeeper - Authentication Routes

Token generation and user management.
"""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, status

from app.auth import (
    Role,
    Token,
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.config import settings
from app.logging_config import get_logger
from app.schemas.requests import TokenRequest
from app.schemas.responses import TokenResponse

logger = get_logger("routes.auth")

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

# Demo users (in production, use database)
DEMO_USERS = {
    "admin": {
        "id": "user_admin_001",
        "username": "admin",
        "password_hash": get_password_hash("admin123"),
        "role": Role.ADMIN,
    },
    "user": {
        "id": "user_standard_001",
        "username": "user",
        "password_hash": get_password_hash("user123"),
        "role": Role.USER,
    },
    "auditor": {
        "id": "user_auditor_001",
        "username": "auditor",
        "password_hash": get_password_hash("auditor123"),
        "role": Role.AUDITOR,
    },
}


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Get access token",
    description="""
    Authenticate and get an access token.
    
    **Demo users:**
    - admin/admin123 (full access)
    - user/user123 (query access only)
    - auditor/auditor123 (read audit logs only)
    """
)
async def login(request: TokenRequest) -> TokenResponse:
    """Authenticate user and return access token."""
    
    # Find user
    user_data = DEMO_USERS.get(request.username)
    
    if not user_data:
        logger.warning(
            "Authentication failed - user not found",
            username=request.username,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Verify password
    if not verify_password(request.password, user_data["password_hash"]):
        logger.warning(
            "Authentication failed - invalid password",
            username=request.username,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create token
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        user_id=user_data["id"],
        username=user_data["username"],
        role=user_data["role"],
        expires_delta=expires_delta,
    )
    
    logger.info(
        "User authenticated",
        username=request.username,
        role=user_data["role"].value,
    )
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.get(
    "/demo-users",
    summary="List demo users",
    description="Get information about demo users for testing."
)
async def list_demo_users() -> list[dict]:
    """List available demo users."""
    return [
        {
            "username": user["username"],
            "role": user["role"].value,
            "description": _get_role_description(user["role"]),
        }
        for user in DEMO_USERS.values()
    ]


def _get_role_description(role: Role) -> str:
    """Get human-readable role description."""
    descriptions = {
        Role.ADMIN: "Full access - query, manage documents, manage policies, view audit logs",
        Role.USER: "Query access only - can submit queries to the Gatekeeper",
        Role.AUDITOR: "Read-only access to audit logs for compliance review",
    }
    return descriptions.get(role, "Unknown role")
