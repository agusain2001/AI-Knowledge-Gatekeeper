"""
AI Knowledge Gatekeeper - SQLAlchemy Database Models

Defines the core database schema for documents, audit logs, and policies.
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class for all database models."""
    
    type_annotation_map = {
        dict[str, Any]: JSON,
        list[str]: JSON,
    }


class Document(Base):
    """
    Knowledge base document storage.
    
    Stores document metadata and content, with reference
    to the vector embeddings stored in ChromaDB.
    """
    
    __tablename__ = "documents"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Document content
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Classification
    source_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
        comment="Type: policy, runbook, ticket, documentation, etc."
    )
    
    # Authority and freshness
    authority_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.5,
        comment="Source authority weight 0.0-1.0"
    )
    
    # Access control
    access_roles: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
        comment="Roles allowed to access this document"
    )
    
    # Metadata
    tags: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list
    )
    
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
        name="metadata",
        comment="Additional metadata"
    )
    
    # Vector DB reference
    embedding_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        comment="Reference to vector in ChromaDB"
    )
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )
    
    # Soft delete
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True
    )
    
    def __repr__(self) -> str:
        return f"<Document(id={self.id}, title='{self.title[:30]}...')>"


class AuditLog(Base):
    """
    Audit log for every query processed.
    
    Tracks the complete decision path for compliance
    and debugging purposes.
    """
    
    __tablename__ = "audit_logs"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Request info
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True
    )
    
    query: Mapped[str] = mapped_column(Text, nullable=False)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    
    # Query analysis
    query_category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="factual, procedural, sensitive, speculative"
    )
    
    risk_level: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        comment="LOW, MEDIUM, HIGH, CRITICAL"
    )
    
    ambiguity_score: Mapped[float] = mapped_column(
        Float,
        nullable=True
    )
    
    detected_intents: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list
    )
    
    # Policy decision
    policy_decision: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="ALLOW, REFUSE, WARN, ESCALATE"
    )
    
    policy_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )
    
    # Sources
    sources_consulted: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list
    )
    
    sources_used: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list
    )
    
    # Response
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    
    response_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="ANSWER, PARTIAL, REFUSAL"
    )
    
    refusal_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )
    
    # Performance
    processing_time_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )
    
    # Full context for debugging
    full_context: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
        comment="Complete request/response context"
    )
    
    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, response_type='{self.response_type}')>"


class PolicyRule(Base):
    """
    Configurable policy rules.
    
    Allows dynamic policy management without code changes.
    """
    
    __tablename__ = "policy_rules"
    
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Policy identification
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
        index=True
    )
    
    description: Mapped[str] = mapped_column(
        Text,
        nullable=True
    )
    
    # Category this policy applies to
    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Query category this applies to"
    )
    
    # Policy rules as JSON
    rules: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        comment="Policy configuration"
    )
    
    # Priority (lower = higher priority)
    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=100
    )
    
    # Status
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True
    )
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )
    
    def __repr__(self) -> str:
        return f"<PolicyRule(name='{self.name}', category='{self.category}')>"
