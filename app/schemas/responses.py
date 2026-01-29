"""
AI Knowledge Gatekeeper - Response Schemas

Pydantic models for API responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class CitationResponse(BaseModel):
    """Citation in a query response."""
    
    source_id: str
    source_title: str
    relevant_text: str


class QueryResponse(BaseModel):
    """Response from the Gatekeeper query endpoint."""
    
    query_id: str = Field(
        description="Unique identifier for this query"
    )
    
    query: str = Field(
        description="Original query"
    )
    
    response_type: str = Field(
        description="Type of response: ANSWER, PARTIAL, REFUSAL, ESCALATION"
    )
    
    answer: str | None = Field(
        default=None,
        description="The generated answer (if available)"
    )
    
    citations: list[CitationResponse] = Field(
        default_factory=list,
        description="Citations from source documents"
    )
    
    confidence_score: float = Field(
        default=0.0,
        description="Confidence score (0.0-1.0)"
    )
    
    refusal_reason: str | None = Field(
        default=None,
        description="Reason if query was refused"
    )
    
    escalation_reason: str | None = Field(
        default=None,
        description="Reason if query was escalated"
    )
    
    warnings: list[str] = Field(
        default_factory=list,
        description="Any warnings about the response"
    )
    
    processing_time_ms: int = Field(
        description="Time to process the query in milliseconds"
    )
    
    # Optional detailed information
    sources: list[dict[str, Any]] | None = Field(
        default=None,
        description="Source documents used (if requested)"
    )
    
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata"
    )


class DocumentResponse(BaseModel):
    """Response for document operations."""
    
    id: UUID
    title: str
    content: str
    source_type: str
    authority_score: float
    access_roles: list[str]
    tags: list[str]
    created_at: datetime
    updated_at: datetime
    is_active: bool
    
    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    """Response for listing documents."""
    
    documents: list[DocumentResponse]
    total: int
    limit: int
    offset: int


class PolicyResponse(BaseModel):
    """Response for policy operations."""
    
    id: UUID
    name: str
    description: str | None
    category: str
    rules: dict[str, Any]
    priority: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class PolicyListResponse(BaseModel):
    """Response for listing policies."""
    
    policies: list[PolicyResponse]
    total: int


class AuditLogResponse(BaseModel):
    """Response for audit log entries."""
    
    id: UUID
    timestamp: datetime
    query: str
    user_id: str
    query_category: str
    risk_level: str
    policy_decision: str
    response_type: str
    confidence_score: float | None
    refusal_reason: str | None
    processing_time_ms: int
    
    class Config:
        from_attributes = True


class AuditLogListResponse(BaseModel):
    """Response for listing audit logs."""
    
    logs: list[AuditLogResponse]
    total: int
    limit: int
    offset: int


class HealthResponse(BaseModel):
    """Response for health check endpoint."""
    
    status: str = Field(
        description="Overall health status: healthy, degraded, unhealthy"
    )
    
    version: str = Field(
        description="Application version"
    )
    
    components: dict[str, dict[str, Any]] = Field(
        default_factory=dict,
        description="Health status of individual components"
    )
    
    timestamp: datetime = Field(
        description="Timestamp of health check"
    )


class TokenResponse(BaseModel):
    """Response for authentication token."""
    
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(
        description="Token expiration time in seconds"
    )


class ErrorResponse(BaseModel):
    """Standard error response."""
    
    error: str = Field(
        description="Error type"
    )
    
    message: str = Field(
        description="Human-readable error message"
    )
    
    detail: Any = Field(
        default=None,
        description="Additional error details"
    )
    
    request_id: str | None = Field(
        default=None,
        description="Request ID for debugging"
    )
