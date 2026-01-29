"""
AI Knowledge Gatekeeper - Response Validator

Final validation before showing response to user.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.components.answer_engine import GeneratedAnswer
from app.components.policy_engine import PolicyDecision, PolicyDecisionType
from app.components.query_analyzer import QueryAnalysis
from app.logging_config import get_logger

logger = get_logger("response_validator")


class ResponseType(str, Enum):
    """Types of final responses."""
    ANSWER = "ANSWER"           # Full answer with citations
    PARTIAL = "PARTIAL"         # Answer with warnings
    REFUSAL = "REFUSAL"         # Cannot answer
    ESCALATION = "ESCALATION"   # Needs human review


@dataclass
class ValidatedResponse:
    """
    Final validated response ready for user.
    
    This is the ultimate output of the Gatekeeper system.
    """
    query: str
    response_type: ResponseType
    
    # Content
    answer: str | None = None
    citations: list[dict[str, str]] = field(default_factory=list)
    
    # Quality
    confidence_score: float = 0.0
    
    # Refusal/Escalation
    refusal_reason: str | None = None
    escalation_reason: str | None = None
    
    # Warnings and metadata
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "response_type": self.response_type.value,
            "answer": self.answer,
            "citations": self.citations,
            "confidence_score": self.confidence_score,
            "refusal_reason": self.refusal_reason,
            "escalation_reason": self.escalation_reason,
            "warnings": self.warnings,
            "metadata": self.metadata,
        }


class ResponseValidator:
    """
    Response Validator Component.
    
    Final validation before showing response to user.
    
    Checks:
    - Are citations present?
    - Confidence above threshold?
    - Policy violations?
    - Extrapolation detected?
    
    Possible outcomes:
    - ANSWER: Full response with citations
    - PARTIAL: Response with warnings
    - REFUSAL: Clear explanation of why we can't answer
    - ESCALATION: Needs human review
    """
    
    # Validation thresholds
    CITATION_REQUIRED_MIN_LENGTH = 50  # Answers > 50 chars need citations
    EXTRAPOLATION_CONFIDENCE_PENALTY = 0.2
    
    def __init__(
        self,
        strict_citations: bool = True,
        allow_partial: bool = True,
    ):
        """
        Initialize the Response Validator.
        
        Args:
            strict_citations: Require citations for all answers
            allow_partial: Allow partial answers with warnings
        """
        self.strict_citations = strict_citations
        self.allow_partial = allow_partial
    
    def validate(
        self,
        analysis: QueryAnalysis,
        policy: PolicyDecision,
        answer: GeneratedAnswer,
    ) -> ValidatedResponse:
        """
        Validate a generated answer.
        
        Args:
            analysis: Query analysis
            policy: Policy decision
            answer: Generated answer
            
        Returns:
            Validated response ready for user
        """
        logger.debug(
            "Validating response",
            query_preview=analysis.query[:50],
            is_answerable=answer.is_answerable,
        )
        
        warnings: list[str] = list(answer.warnings)
        metadata: dict[str, Any] = {
            "category": analysis.category.value,
            "risk_level": analysis.risk_level.value,
            "policy_name": policy.policy_name,
            "sources_used": answer.sources_used,
        }
        
        # Check if it's a policy-driven refusal
        if policy.decision == PolicyDecisionType.REFUSE:
            logger.info(
                "Response refused by policy",
                policy_name=policy.policy_name,
            )
            return ValidatedResponse(
                query=analysis.query,
                response_type=ResponseType.REFUSAL,
                refusal_reason=policy.reason,
                warnings=policy.warnings,
                metadata=metadata,
            )
        
        # Check if it's a policy-driven escalation
        if policy.decision == PolicyDecisionType.ESCALATE:
            logger.info(
                "Response escalated by policy",
                policy_name=policy.policy_name,
            )
            return ValidatedResponse(
                query=analysis.query,
                response_type=ResponseType.ESCALATION,
                escalation_reason=policy.reason,
                warnings=policy.warnings,
                metadata=metadata,
            )
        
        # Check if answer is unanswerable
        if not answer.is_answerable:
            logger.info(
                "Answer is unanswerable",
                reason=answer.unanswerable_reason,
            )
            return ValidatedResponse(
                query=analysis.query,
                response_type=ResponseType.REFUSAL,
                refusal_reason=answer.unanswerable_reason or "Unable to answer this question.",
                warnings=warnings,
                metadata=metadata,
            )
        
        # Calculate effective confidence
        effective_confidence = answer.confidence_score
        
        # Penalize extrapolation
        if answer.extrapolation_detected:
            effective_confidence -= self.EXTRAPOLATION_CONFIDENCE_PENALTY
            warnings.append("Response may contain extrapolation beyond source material.")
        
        # Check citation requirement
        if self.strict_citations and len(answer.answer_text) > self.CITATION_REQUIRED_MIN_LENGTH:
            if not answer.has_citations:
                warnings.append("Response lacks citations from source material.")
                effective_confidence -= 0.1
        
        # Check confidence threshold
        if effective_confidence < policy.min_confidence:
            if self.allow_partial:
                logger.info(
                    "Confidence below threshold, returning partial",
                    effective=effective_confidence,
                    required=policy.min_confidence,
                )
                warnings.append(
                    f"Response confidence ({effective_confidence:.0%}) is below "
                    f"required threshold ({policy.min_confidence:.0%})."
                )
                return ValidatedResponse(
                    query=analysis.query,
                    response_type=ResponseType.PARTIAL,
                    answer=answer.answer_text,
                    citations=[c.to_dict() for c in answer.citations],
                    confidence_score=effective_confidence,
                    warnings=warnings,
                    metadata=metadata,
                )
            else:
                logger.info(
                    "Confidence too low, refusing",
                    effective=effective_confidence,
                    required=policy.min_confidence,
                )
                return ValidatedResponse(
                    query=analysis.query,
                    response_type=ResponseType.REFUSAL,
                    refusal_reason=(
                        f"Cannot provide a confident answer. "
                        f"Confidence ({effective_confidence:.0%}) is below "
                        f"required threshold ({policy.min_confidence:.0%})."
                    ),
                    confidence_score=effective_confidence,
                    warnings=warnings,
                    metadata=metadata,
                )
        
        # Add policy warnings
        warnings.extend(policy.warnings)
        
        # Determine response type
        response_type = ResponseType.PARTIAL if warnings else ResponseType.ANSWER
        
        logger.info(
            "Response validated",
            response_type=response_type.value,
            confidence=effective_confidence,
            warnings_count=len(warnings),
        )
        
        return ValidatedResponse(
            query=analysis.query,
            response_type=response_type,
            answer=answer.answer_text,
            citations=[c.to_dict() for c in answer.citations],
            confidence_score=effective_confidence,
            warnings=warnings,
            metadata=metadata,
        )
    
    def validate_refusal(
        self,
        query: str,
        reason: str,
        policy_name: str | None = None,
    ) -> ValidatedResponse:
        """
        Create a validated refusal response.
        
        Args:
            query: Original query
            reason: Refusal reason
            policy_name: Policy that triggered refusal
            
        Returns:
            Validated refusal response
        """
        return ValidatedResponse(
            query=query,
            response_type=ResponseType.REFUSAL,
            refusal_reason=reason,
            metadata={
                "policy_name": policy_name,
            }
        )
    
    def validate_escalation(
        self,
        query: str,
        reason: str,
        policy_name: str | None = None,
    ) -> ValidatedResponse:
        """
        Create a validated escalation response.
        
        Args:
            query: Original query
            reason: Escalation reason
            policy_name: Policy that triggered escalation
            
        Returns:
            Validated escalation response
        """
        return ValidatedResponse(
            query=query,
            response_type=ResponseType.ESCALATION,
            escalation_reason=reason,
            metadata={
                "policy_name": policy_name,
            }
        )
