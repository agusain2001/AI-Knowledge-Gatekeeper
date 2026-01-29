"""
AI Knowledge Gatekeeper - Answer Engine

Generates structured, grounded answers with mandatory citations.
"""

import json
from dataclasses import dataclass, field
from typing import Any

from app.components.llm_client import LLMClient, get_llm_client
from app.components.policy_engine import PolicyDecision
from app.components.query_analyzer import QueryAnalysis
from app.components.retrieval import RetrievalResult, RetrievedSource
from app.logging_config import get_logger

logger = get_logger("answer_engine")


@dataclass
class Citation:
    """A citation to a source document."""
    source_id: str
    source_title: str
    relevant_text: str
    
    def to_dict(self) -> dict[str, str]:
        return {
            "source_id": self.source_id,
            "source_title": self.source_title,
            "relevant_text": self.relevant_text,
        }


@dataclass
class GeneratedAnswer:
    """
    A generated answer with citations and confidence.
    
    This is the output of the Answer Engine before validation.
    """
    query: str
    answer_text: str
    citations: list[Citation]
    confidence_score: float
    sources_used: list[str]
    
    # Quality indicators
    extrapolation_detected: bool = False
    has_citations: bool = True
    unanswerable_reason: str | None = None
    
    # Metadata
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    
    @property
    def is_answerable(self) -> bool:
        """Check if the query was answerable."""
        return self.unanswerable_reason is None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "answer_text": self.answer_text,
            "citations": [c.to_dict() for c in self.citations],
            "confidence_score": self.confidence_score,
            "sources_used": self.sources_used,
            "extrapolation_detected": self.extrapolation_detected,
            "has_citations": self.has_citations,
            "unanswerable_reason": self.unanswerable_reason,
            "warnings": self.warnings,
        }


class AnswerEngine:
    """
    Answer Engine Component.
    
    Generates structured, grounded answers based on retrieved sources.
    
    Key constraints:
    - Strict schema output
    - Mandatory citations for every claim
    - No extrapolation beyond sources
    - Confidence scoring per statement
    """
    
    def __init__(self, llm_client: LLMClient | None = None):
        """
        Initialize the Answer Engine.
        
        Args:
            llm_client: Optional LLM client instance
        """
        self.llm_client = llm_client or get_llm_client()
    
    async def generate(
        self,
        analysis: QueryAnalysis,
        policy: PolicyDecision,
        retrieval: RetrievalResult,
    ) -> GeneratedAnswer:
        """
        Generate an answer for the query.
        
        Args:
            analysis: Query analysis
            policy: Policy decision with constraints
            retrieval: Retrieved sources
            
        Returns:
            Generated answer with citations
        """
        logger.debug(
            "Generating answer",
            query_preview=analysis.query[:50],
            sources_count=len(retrieval.sources),
        )
        
        # Check if we have sources
        if not retrieval.sources:
            logger.info("No sources available for answer")
            return GeneratedAnswer(
                query=analysis.query,
                answer_text="",
                citations=[],
                confidence_score=0.0,
                sources_used=[],
                unanswerable_reason="No relevant sources found to answer this question.",
                warnings=["No sources available"],
            )
        
        # Check if sources meet policy requirements
        if not retrieval.has_sufficient_sources(policy.required_sources):
            logger.info(
                "Insufficient sources",
                required=policy.required_sources,
                found=len(retrieval.sources),
            )
            return GeneratedAnswer(
                query=analysis.query,
                answer_text="",
                citations=[],
                confidence_score=0.0,
                sources_used=[s.document_id for s in retrieval.sources],
                unanswerable_reason=f"Found {len(retrieval.sources)} source(s) but {policy.required_sources} required.",
                warnings=retrieval.warnings,
            )
        
        # Prepare sources for LLM
        sources_data = [
            {
                "document_id": s.document_id,
                "title": s.title,
                "content": s.content,
                "source_type": s.source_type,
                "authority_score": s.authority_score,
                "freshness_score": s.freshness_score,
            }
            for s in retrieval.sources
        ]
        
        # Context for LLM
        context = {
            "category": analysis.category.value,
            "risk_level": analysis.risk_level.value,
            "required_confidence": policy.min_confidence,
            "detected_intents": [i.value for i in analysis.detected_intents],
        }
        
        try:
            # Generate answer via LLM
            llm_response = await self.llm_client.generate_answer(
                query=analysis.query,
                sources=sources_data,
                context=context,
            )
            
            # Parse LLM response
            answer = self._parse_llm_response(
                analysis.query,
                llm_response.content,
                retrieval,
            )
            
            logger.info(
                "Answer generated",
                confidence=answer.confidence_score,
                citations_count=len(answer.citations),
                is_answerable=answer.is_answerable,
            )
            
            return answer
            
        except Exception as e:
            logger.error(
                "Answer generation failed",
                error=str(e),
            )
            return GeneratedAnswer(
                query=analysis.query,
                answer_text="",
                citations=[],
                confidence_score=0.0,
                sources_used=[s.document_id for s in retrieval.sources],
                unanswerable_reason=f"Failed to generate answer: {str(e)}",
                warnings=["LLM generation failed"],
            )
    
    def _parse_llm_response(
        self,
        query: str,
        response_content: str,
        retrieval: RetrievalResult,
    ) -> GeneratedAnswer:
        """
        Parse the LLM's JSON response into a GeneratedAnswer.
        
        Args:
            query: Original query
            response_content: LLM response content
            retrieval: Retrieval result for source validation
            
        Returns:
            Parsed GeneratedAnswer
        """
        try:
            data = json.loads(response_content)
        except json.JSONDecodeError as e:
            logger.warning(
                "Failed to parse LLM JSON response",
                error=str(e),
            )
            # Try to extract answer from raw text
            return GeneratedAnswer(
                query=query,
                answer_text=response_content,
                citations=[],
                confidence_score=0.5,
                sources_used=[s.document_id for s in retrieval.sources],
                has_citations=False,
                warnings=["Response was not valid JSON"],
            )
        
        # Extract answer text
        answer_text = data.get("answer", "")
        
        # Extract citations
        citations = []
        for cite_data in data.get("citations", []):
            if isinstance(cite_data, dict):
                citations.append(Citation(
                    source_id=cite_data.get("source_id", ""),
                    source_title=cite_data.get("source_title", ""),
                    relevant_text=cite_data.get("relevant_text", ""),
                ))
        
        # Extract confidence
        confidence = data.get("confidence", 0.5)
        if isinstance(confidence, str):
            try:
                confidence = float(confidence)
            except ValueError:
                confidence = 0.5
        confidence = max(0.0, min(1.0, confidence))
        
        # Check for extrapolation
        extrapolation = data.get("extrapolation_detected", False)
        
        # Get unanswerable reason
        unanswerable_reason = data.get("unanswerable_reason")
        
        # Get warnings
        warnings = data.get("warnings", [])
        if not isinstance(warnings, list):
            warnings = [str(warnings)]
        
        # Add retrieval warnings
        warnings.extend(retrieval.warnings)
        
        return GeneratedAnswer(
            query=query,
            answer_text=answer_text,
            citations=citations,
            confidence_score=confidence,
            sources_used=[s.document_id for s in retrieval.sources],
            extrapolation_detected=extrapolation,
            has_citations=len(citations) > 0,
            unanswerable_reason=unanswerable_reason,
            warnings=warnings,
        )
    
    async def generate_refusal(
        self,
        analysis: QueryAnalysis,
        policy: PolicyDecision,
    ) -> GeneratedAnswer:
        """
        Generate a refusal response.
        
        Used when the Policy Engine decides to refuse the query.
        
        Args:
            analysis: Query analysis
            policy: Policy decision with refusal reason
            
        Returns:
            Refusal as a GeneratedAnswer
        """
        logger.info(
            "Generating refusal",
            policy_name=policy.policy_name,
            reason=policy.reason,
        )
        
        return GeneratedAnswer(
            query=analysis.query,
            answer_text="",
            citations=[],
            confidence_score=0.0,
            sources_used=[],
            unanswerable_reason=policy.reason,
            warnings=policy.warnings,
            metadata={
                "refused_by_policy": policy.policy_name,
                "decision_type": policy.decision.value,
            }
        )
