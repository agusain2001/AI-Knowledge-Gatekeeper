"""
AI Knowledge Gatekeeper - Request Schemas

Pydantic models for API request validation.
"""

from typing import Any

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """Request for processing a query through the Gatekeeper."""
    
    query: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="The query to process",
        examples=["What is our vacation policy?"]
    )
    
    context: dict[str, Any] | None = Field(
        default=None,
        description="Optional additional context"
    )
    
    max_sources: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of sources to consider"
    )
    
    include_sources: bool = Field(
        default=True,
        description="Whether to include source details in response"
    )


class DocumentCreateRequest(BaseModel):
    """Request for creating a new document in the knowledge base."""
    
    title: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Document title"
    )
    
    content: str = Field(
        ...,
        min_length=1,
        description="Document content"
    )
    
    source_type: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Type of source (e.g., 'policy', 'runbook', 'documentation')",
        examples=["policy", "runbook", "ticket", "documentation"]
    )
    
    authority_score: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Source authority weight (0.0-1.0)"
    )
    
    access_roles: list[str] = Field(
        default_factory=list,
        description="Roles allowed to access this document (empty = public)"
    )
    
    tags: list[str] = Field(
        default_factory=list,
        description="Tags for categorization"
    )
    
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata"
    )


class DocumentUpdateRequest(BaseModel):
    """Request for updating an existing document."""
    
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        description="Updated title"
    )
    
    content: str | None = Field(
        default=None,
        min_length=1,
        description="Updated content"
    )
    
    source_type: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Updated source type"
    )
    
    authority_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Updated authority score"
    )
    
    access_roles: list[str] | None = Field(
        default=None,
        description="Updated access roles"
    )
    
    tags: list[str] | None = Field(
        default=None,
        description="Updated tags"
    )
    
    metadata: dict[str, Any] | None = Field(
        default=None,
        description="Updated metadata"
    )


class PolicyCreateRequest(BaseModel):
    """Request for creating a new policy rule."""
    
    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique policy name"
    )
    
    description: str = Field(
        default="",
        max_length=1000,
        description="Policy description"
    )
    
    category: str = Field(
        ...,
        description="Query category this applies to"
    )
    
    rules: dict[str, Any] = Field(
        ...,
        description="Policy rules configuration"
    )
    
    priority: int = Field(
        default=100,
        ge=1,
        le=10000,
        description="Priority (lower = higher priority)"
    )
    
    is_active: bool = Field(
        default=True,
        description="Whether policy is active"
    )


class AuditQueryRequest(BaseModel):
    """Request for querying audit logs."""
    
    user_id: str | None = Field(
        default=None,
        description="Filter by user ID"
    )
    
    response_type: str | None = Field(
        default=None,
        description="Filter by response type (ANSWER, PARTIAL, REFUSAL)"
    )
    
    risk_level: str | None = Field(
        default=None,
        description="Filter by risk level"
    )
    
    start_date: str | None = Field(
        default=None,
        description="Start date (ISO format)"
    )
    
    end_date: str | None = Field(
        default=None,
        description="End date (ISO format)"
    )
    
    limit: int = Field(
        default=50,
        ge=1,
        le=500,
        description="Maximum number of results"
    )
    
    offset: int = Field(
        default=0,
        ge=0,
        description="Result offset for pagination"
    )


class TokenRequest(BaseModel):
    """Request for generating an access token."""
    
    username: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Username"
    )
    
    password: str = Field(
        ...,
        min_length=1,
        description="Password"
    )
