"""
AI Knowledge Gatekeeper - Authentication & Authorization

Role-based access control (RBAC) for the Gatekeeper system.
"""

from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel

from app.config import settings


# =============================================================================
# PASSWORD HASHING
# =============================================================================

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash a password for storage."""
    return pwd_context.hash(password)


# =============================================================================
# ROLES & PERMISSIONS
# =============================================================================

class Role(str, Enum):
    """User roles for access control."""
    ADMIN = "admin"      # Full access, policy management
    USER = "user"        # Query access
    AUDITOR = "auditor"  # Read-only audit access


class Permission(str, Enum):
    """Granular permissions."""
    QUERY = "query"
    MANAGE_DOCUMENTS = "manage_documents"
    MANAGE_POLICIES = "manage_policies"
    VIEW_AUDIT = "view_audit"
    ADMIN = "admin"


# Role to permissions mapping
ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.ADMIN: {
        Permission.QUERY,
        Permission.MANAGE_DOCUMENTS,
        Permission.MANAGE_POLICIES,
        Permission.VIEW_AUDIT,
        Permission.ADMIN,
    },
    Role.USER: {
        Permission.QUERY,
    },
    Role.AUDITOR: {
        Permission.VIEW_AUDIT,
    },
}


# =============================================================================
# TOKEN MODELS
# =============================================================================

class TokenData(BaseModel):
    """Data encoded in JWT token."""
    user_id: str
    username: str
    role: Role
    exp: datetime


class Token(BaseModel):
    """Token response model."""
    access_token: str
    token_type: str = "bearer"


class User(BaseModel):
    """User model for authentication."""
    id: str
    username: str
    role: Role
    hashed_password: str
    is_active: bool = True


# =============================================================================
# JWT OPERATIONS
# =============================================================================

def create_access_token(
    user_id: str,
    username: str,
    role: Role,
    expires_delta: timedelta | None = None
) -> str:
    """
    Create a JWT access token.
    
    Args:
        user_id: Unique user identifier
        username: Username
        role: User's role
        expires_delta: Optional custom expiration time
        
    Returns:
        Encoded JWT token
    """
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.access_token_expire_minutes
        )
    
    to_encode = {
        "sub": user_id,
        "username": username,
        "role": role.value,
        "exp": expire,
    }
    
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> TokenData:
    """
    Decode and validate a JWT access token.
    
    Args:
        token: JWT token string
        
    Returns:
        Decoded token data
        
    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.algorithm]
        )
        
        user_id: str = payload.get("sub", "")
        username: str = payload.get("username", "")
        role_str: str = payload.get("role", "")
        exp: int = payload.get("exp", 0)
        
        if not user_id or not username or not role_str:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload"
            )
        
        return TokenData(
            user_id=user_id,
            username=username,
            role=Role(role_str),
            exp=datetime.fromtimestamp(exp, tz=timezone.utc)
        )
        
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Could not validate credentials: {e}"
        )


# =============================================================================
# DEPENDENCIES
# =============================================================================

security = HTTPBearer()


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)]
) -> TokenData:
    """
    FastAPI dependency to get current authenticated user.
    
    Args:
        credentials: HTTP Bearer token credentials
        
    Returns:
        Decoded token data with user information
    """
    return decode_access_token(credentials.credentials)


def require_permission(permission: Permission):
    """
    Factory for permission-checking dependencies.
    
    Args:
        permission: Required permission
        
    Returns:
        FastAPI dependency function
    """
    async def check_permission(
        user: Annotated[TokenData, Depends(get_current_user)]
    ) -> TokenData:
        user_permissions = ROLE_PERMISSIONS.get(user.role, set())
        
        if permission not in user_permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {permission.value} required"
            )
        
        return user
    
    return check_permission


def require_role(role: Role):
    """
    Factory for role-checking dependencies.
    
    Args:
        role: Required role
        
    Returns:
        FastAPI dependency function
    """
    async def check_role(
        user: Annotated[TokenData, Depends(get_current_user)]
    ) -> TokenData:
        if user.role != role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role required: {role.value}"
            )
        
        return user
    
    return check_role


# Convenience dependencies
RequireQuery = Depends(require_permission(Permission.QUERY))
RequireManageDocuments = Depends(require_permission(Permission.MANAGE_DOCUMENTS))
RequireManagePolicies = Depends(require_permission(Permission.MANAGE_POLICIES))
RequireViewAudit = Depends(require_permission(Permission.VIEW_AUDIT))
RequireAdmin = Depends(require_permission(Permission.ADMIN))
