"""
AI Knowledge Gatekeeper - Main Gatekeeper Routes

Core query processing endpoint.
"""

import time
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import TokenData, get_current_user, Permission, require_permission
from app.components.query_analyzer import QueryAnalyzer
from app.components.policy_engine import PolicyEngine, PolicyDecisionType
from app.components.retrieval import RetrievalLayer
from app.components.answer_engine import AnswerEngine
from app.components.response_validator import ResponseValidator, ResponseType
from app.logging_config import audit_logger, get_logger
from app.models.database import get_db
from app.models.models import AuditLog
from app.schemas.requests import QueryRequest
from app.schemas.responses import QueryResponse, CitationResponse

logger = get_logger("routes.gatekeeper")

router = APIRouter(prefix="/api/v1", tags=["Gatekeeper"])

# Initialize components
query_analyzer = QueryAnalyzer()
policy_engine = PolicyEngine()
retrieval_layer = RetrievalLayer()
answer_engine = AnswerEngine()
response_validator = ResponseValidator()


@router.post(
    "/query",
    response_model=QueryResponse,
    summary="Process a query through the Gatekeeper",
    description="""
    Submit a query for processing through the AI Knowledge Gatekeeper.
    
    The query goes through:
    1. **Query Analyzer**: Classifies intent, risk level, and ambiguity
    2. **Policy Engine**: Determines if the query can be answered
    3. **Retrieval Layer**: Fetches relevant sources with access control
    4. **Answer Engine**: Generates a grounded response
    5. **Response Validator**: Final validation before response
    
    Possible response types:
    - **ANSWER**: Full response with citations
    - **PARTIAL**: Response with warnings
    - **REFUSAL**: Query cannot be answered (with explanation)
    - **ESCALATION**: Needs human review
    """
)
async def process_query(
    request: QueryRequest,
    user: Annotated[TokenData, Depends(require_permission(Permission.QUERY))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> QueryResponse:
    """Process a query through the Gatekeeper pipeline."""
    
    start_time = time.time()
    query_id = str(uuid.uuid4())
    
    logger.info(
        "Processing query",
        query_id=query_id,
        user_id=user.user_id,
        query_preview=request.query[:50],
    )
    
    try:
        # Step 1: Analyze the query
        analysis = query_analyzer.analyze(request.query)
        
        audit_logger.log_query(
            query_id=query_id,
            query=request.query,
            user_id=user.user_id,
            category=analysis.category.value,
            risk_level=analysis.risk_level.value,
            ambiguity_score=analysis.ambiguity_score,
            detected_intents=[i.value for i in analysis.detected_intents],
        )
        
        # Step 2: Evaluate against policies
        policy_decision = policy_engine.evaluate(analysis)
        
        audit_logger.log_policy_decision(
            query_id=query_id,
            decision=policy_decision.decision.value,
            policy_name=policy_decision.policy_name,
            reason=policy_decision.reason,
        )
        
        # Handle immediate refusal/escalation
        if policy_decision.decision == PolicyDecisionType.REFUSE:
            processing_time = int((time.time() - start_time) * 1000)
            
            response = QueryResponse(
                query_id=query_id,
                query=request.query,
                response_type=ResponseType.REFUSAL.value,
                refusal_reason=policy_decision.reason,
                warnings=policy_decision.warnings,
                processing_time_ms=processing_time,
                metadata={
                    "policy_name": policy_decision.policy_name,
                    "category": analysis.category.value,
                    "risk_level": analysis.risk_level.value,
                }
            )
            
            await _save_audit_log(
                db, query_id, request.query, user.user_id, analysis,
                policy_decision, ResponseType.REFUSAL, None,
                policy_decision.reason, processing_time
            )
            
            return response
        
        if policy_decision.decision == PolicyDecisionType.ESCALATE:
            processing_time = int((time.time() - start_time) * 1000)
            
            response = QueryResponse(
                query_id=query_id,
                query=request.query,
                response_type=ResponseType.ESCALATION.value,
                escalation_reason=policy_decision.reason,
                warnings=policy_decision.warnings,
                processing_time_ms=processing_time,
                metadata={
                    "policy_name": policy_decision.policy_name,
                    "category": analysis.category.value,
                    "risk_level": analysis.risk_level.value,
                }
            )
            
            await _save_audit_log(
                db, query_id, request.query, user.user_id, analysis,
                policy_decision, ResponseType.ESCALATION, None,
                policy_decision.reason, processing_time
            )
            
            return response
        
        # Step 3: Retrieve relevant sources
        user_roles = [user.role.value]  # Convert role enum to string list
        
        retrieval_result = await retrieval_layer.retrieve(
            analysis=analysis,
            policy=policy_decision,
            user_roles=user_roles,
            db=db,
            max_results=request.max_sources,
        )
        
        audit_logger.log_retrieval(
            query_id=query_id,
            sources_found=retrieval_result.total_found,
            sources_used=[s.document_id for s in retrieval_result.sources],
        )
        
        # Step 4: Generate answer
        generated_answer = await answer_engine.generate(
            analysis=analysis,
            policy=policy_decision,
            retrieval=retrieval_result,
        )
        
        # Step 5: Validate response
        validated = response_validator.validate(
            analysis=analysis,
            policy=policy_decision,
            answer=generated_answer,
        )
        
        processing_time = int((time.time() - start_time) * 1000)
        
        audit_logger.log_response(
            query_id=query_id,
            response_type=validated.response_type.value,
            confidence_score=validated.confidence_score,
            processing_time_ms=processing_time,
            refusal_reason=validated.refusal_reason,
        )
        
        # Build response
        citations = [
            CitationResponse(**c) for c in validated.citations
        ]
        
        sources_data = None
        if request.include_sources and retrieval_result.sources:
            sources_data = [
                {
                    "document_id": s.document_id,
                    "title": s.title,
                    "source_type": s.source_type,
                    "similarity_score": s.similarity_score,
                    "authority_score": s.authority_score,
                }
                for s in retrieval_result.sources
            ]
        
        response = QueryResponse(
            query_id=query_id,
            query=request.query,
            response_type=validated.response_type.value,
            answer=validated.answer,
            citations=citations,
            confidence_score=validated.confidence_score,
            refusal_reason=validated.refusal_reason,
            escalation_reason=validated.escalation_reason,
            warnings=validated.warnings,
            processing_time_ms=processing_time,
            sources=sources_data,
            metadata=validated.metadata,
        )
        
        # Save audit log
        await _save_audit_log(
            db, query_id, request.query, user.user_id, analysis,
            policy_decision, validated.response_type,
            validated.confidence_score, validated.refusal_reason,
            processing_time, retrieval_result.sources
        )
        
        logger.info(
            "Query processed",
            query_id=query_id,
            response_type=validated.response_type.value,
            processing_time_ms=processing_time,
        )
        
        return response
        
    except Exception as e:
        processing_time = int((time.time() - start_time) * 1000)
        
        logger.error(
            "Query processing failed",
            query_id=query_id,
            error=str(e),
            error_type=type(e).__name__,
        )
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Query processing failed: {str(e)}"
        )


async def _save_audit_log(
    db: AsyncSession,
    query_id: str,
    query: str,
    user_id: str,
    analysis,
    policy_decision,
    response_type: ResponseType,
    confidence_score: float | None,
    refusal_reason: str | None,
    processing_time_ms: int,
    sources: list | None = None,
) -> None:
    """Save an audit log entry to the database."""
    try:
        audit_log = AuditLog(
            id=uuid.UUID(query_id),
            timestamp=datetime.now(timezone.utc),
            query=query,
            user_id=user_id,
            query_category=analysis.category.value,
            risk_level=analysis.risk_level.value,
            ambiguity_score=analysis.ambiguity_score,
            detected_intents=[i.value for i in analysis.detected_intents],
            policy_decision=policy_decision.decision.value,
            policy_name=policy_decision.policy_name,
            sources_consulted=[s.document_id for s in sources] if sources else [],
            sources_used=[s.document_id for s in sources] if sources else [],
            confidence_score=confidence_score,
            response_type=response_type.value,
            refusal_reason=refusal_reason,
            processing_time_ms=processing_time_ms,
            full_context={
                "required_confidence": policy_decision.min_confidence,
                "warnings": policy_decision.warnings,
            }
        )
        
        db.add(audit_log)
        await db.flush()
        
    except Exception as e:
        logger.warning(
            "Failed to save audit log",
            query_id=query_id,
            error=str(e),
        )
