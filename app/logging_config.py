"""
AI Knowledge Gatekeeper - Structured Logging Configuration

Provides structured JSON logging for auditability and observability.
"""

import logging
import sys
from typing import Any

import structlog
from structlog.types import Processor

from app.config import settings


def setup_logging() -> None:
    """
    Configure structured logging for the application.
    
    Uses structlog for structured JSON logging in production
    and pretty console output in development.
    """
    
    # Determine processors based on log format
    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]
    
    if settings.log_format == "json":
        # Production: JSON output
        processors: list[Processor] = shared_processors + [
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ]
    else:
        # Development: Pretty console output
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(colors=True),
        ]
    
    # Configure structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, settings.log_level)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Configure standard library logging to use structlog
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, settings.log_level),
    )


def get_logger(name: str = "gatekeeper") -> structlog.BoundLogger:
    """
    Get a configured logger instance.
    
    Args:
        name: Logger name for context
        
    Returns:
        Configured structlog logger
    """
    return structlog.get_logger(name)


class AuditLogger:
    """
    Specialized logger for audit trail entries.
    
    Ensures all required audit fields are present and logs
    in a consistent format for compliance.
    """
    
    def __init__(self):
        self._logger = get_logger("audit")
    
    def log_query(
        self,
        query_id: str,
        query: str,
        user_id: str,
        category: str,
        risk_level: str,
        **extra: Any
    ) -> None:
        """Log incoming query for audit."""
        self._logger.info(
            "query_received",
            query_id=query_id,
            query=query,
            user_id=user_id,
            category=category,
            risk_level=risk_level,
            **extra
        )
    
    def log_policy_decision(
        self,
        query_id: str,
        decision: str,
        policy_name: str,
        reason: str | None = None,
        **extra: Any
    ) -> None:
        """Log policy engine decision for audit."""
        self._logger.info(
            "policy_decision",
            query_id=query_id,
            decision=decision,
            policy_name=policy_name,
            reason=reason,
            **extra
        )
    
    def log_retrieval(
        self,
        query_id: str,
        sources_found: int,
        sources_used: list[str],
        **extra: Any
    ) -> None:
        """Log retrieval layer results for audit."""
        self._logger.info(
            "retrieval_completed",
            query_id=query_id,
            sources_found=sources_found,
            sources_used=sources_used,
            **extra
        )
    
    def log_response(
        self,
        query_id: str,
        response_type: str,
        confidence_score: float,
        processing_time_ms: int,
        refusal_reason: str | None = None,
        **extra: Any
    ) -> None:
        """Log final response for audit."""
        self._logger.info(
            "response_generated",
            query_id=query_id,
            response_type=response_type,
            confidence_score=confidence_score,
            processing_time_ms=processing_time_ms,
            refusal_reason=refusal_reason,
            **extra
        )


# Singleton audit logger
audit_logger = AuditLogger()
