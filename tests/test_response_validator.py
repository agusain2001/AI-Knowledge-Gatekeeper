"""
Tests for Response Validator component.
"""

import pytest

from app.components.query_analyzer import (
    QueryAnalysis,
    QueryCategory,
    RiskLevel,
    Intent,
)
from app.components.policy_engine import (
    PolicyDecision,
    PolicyDecisionType,
)
from app.components.answer_engine import (
    GeneratedAnswer,
    Citation,
)
from app.components.response_validator import (
    ResponseValidator,
    ResponseType,
)


class TestResponseValidator:
    """Test suite for ResponseValidator."""
    
    @pytest.fixture
    def validator(self):
        """Create a ResponseValidator instance."""
        return ResponseValidator()
    
    @pytest.fixture
    def sample_analysis(self):
        """Create a sample QueryAnalysis."""
        return QueryAnalysis(
            query="What is our vacation policy?",
            category=QueryCategory.SENSITIVE,
            risk_level=RiskLevel.MEDIUM,
            detected_intents=[Intent.HR],
            ambiguity_score=0.2,
            required_confidence=0.8,
        )
    
    @pytest.fixture
    def allow_policy(self):
        """Create an allow PolicyDecision."""
        return PolicyDecision(
            decision=PolicyDecisionType.ALLOW,
            policy_name="hr_moderate_confidence",
            reason="HR information can be provided.",
            min_confidence=0.8,
            required_sources=1,
        )
    
    @pytest.fixture
    def refuse_policy(self):
        """Create a refuse PolicyDecision."""
        return PolicyDecision(
            decision=PolicyDecisionType.REFUSE,
            policy_name="financial_advice_block",
            reason="Cannot provide financial advice.",
        )
    
    # ==========================================================================
    # Policy Refusal Tests
    # ==========================================================================
    
    def test_policy_refusal_returned(self, validator, sample_analysis, refuse_policy):
        """Test that policy refusals are passed through."""
        answer = GeneratedAnswer(
            query=sample_analysis.query,
            answer_text="Some answer",
            citations=[],
            confidence_score=0.9,
            sources_used=[],
        )
        
        result = validator.validate(sample_analysis, refuse_policy, answer)
        
        assert result.response_type == ResponseType.REFUSAL
        assert result.refusal_reason == refuse_policy.reason
    
    def test_policy_escalation_returned(self, validator, sample_analysis):
        """Test that policy escalations are passed through."""
        escalate_policy = PolicyDecision(
            decision=PolicyDecisionType.ESCALATE,
            policy_name="personal_data_escalate",
            reason="Requires human review.",
        )
        
        answer = GeneratedAnswer(
            query=sample_analysis.query,
            answer_text="",
            citations=[],
            confidence_score=0.0,
            sources_used=[],
        )
        
        result = validator.validate(sample_analysis, escalate_policy, answer)
        
        assert result.response_type == ResponseType.ESCALATION
        assert result.escalation_reason == escalate_policy.reason
    
    # ==========================================================================
    # Confidence Threshold Tests
    # ==========================================================================
    
    def test_high_confidence_answer_approved(
        self, validator, sample_analysis, allow_policy
    ):
        """Test that high confidence answers are approved."""
        answer = GeneratedAnswer(
            query=sample_analysis.query,
            answer_text="Our vacation policy is 20 days per year.",
            citations=[
                Citation(
                    source_id="doc1",
                    source_title="Employee Handbook",
                    relevant_text="20 days vacation",
                )
            ],
            confidence_score=0.9,
            sources_used=["doc1"],
        )
        
        result = validator.validate(sample_analysis, allow_policy, answer)
        
        assert result.response_type in [ResponseType.ANSWER, ResponseType.PARTIAL]
        assert result.answer is not None
    
    def test_low_confidence_becomes_partial(
        self, validator, sample_analysis, allow_policy
    ):
        """Test that low confidence answers become partial."""
        answer = GeneratedAnswer(
            query=sample_analysis.query,
            answer_text="Vacation policy might be 15 days.",
            citations=[],
            confidence_score=0.5,  # Below threshold
            sources_used=["doc1"],
        )
        
        result = validator.validate(sample_analysis, allow_policy, answer)
        
        assert result.response_type == ResponseType.PARTIAL
        assert len(result.warnings) > 0
    
    # ==========================================================================
    # Unanswerable Tests
    # ==========================================================================
    
    def test_unanswerable_becomes_refusal(
        self, validator, sample_analysis, allow_policy
    ):
        """Test that unanswerable queries become refusals."""
        answer = GeneratedAnswer(
            query=sample_analysis.query,
            answer_text="",
            citations=[],
            confidence_score=0.0,
            sources_used=[],
            unanswerable_reason="No relevant sources found.",
        )
        
        result = validator.validate(sample_analysis, allow_policy, answer)
        
        assert result.response_type == ResponseType.REFUSAL
        assert "sources" in result.refusal_reason.lower()
    
    # ==========================================================================
    # Extrapolation Tests
    # ==========================================================================
    
    def test_extrapolation_adds_warning(
        self, validator, sample_analysis, allow_policy
    ):
        """Test that extrapolation detection adds warnings."""
        answer = GeneratedAnswer(
            query=sample_analysis.query,
            answer_text="Based on the policy, you probably get 20 days.",
            citations=[
                Citation(
                    source_id="doc1",
                    source_title="Handbook",
                    relevant_text="vacation days",
                )
            ],
            confidence_score=0.85,
            sources_used=["doc1"],
            extrapolation_detected=True,
        )
        
        result = validator.validate(sample_analysis, allow_policy, answer)
        
        # Should have extrapolation warning
        assert any("extrapolation" in w.lower() for w in result.warnings)
    
    def test_extrapolation_reduces_confidence(
        self, validator, sample_analysis, allow_policy
    ):
        """Test that extrapolation reduces effective confidence."""
        answer = GeneratedAnswer(
            query=sample_analysis.query,
            answer_text="Probably 20 days vacation.",
            citations=[
                Citation(
                    source_id="doc1",
                    source_title="Handbook",
                    relevant_text="vacation",
                )
            ],
            confidence_score=0.85,  # Just above threshold
            sources_used=["doc1"],
            extrapolation_detected=True,
        )
        
        result = validator.validate(sample_analysis, allow_policy, answer)
        
        # Effective confidence should be reduced
        assert result.confidence_score < 0.85
    
    # ==========================================================================
    # Citation Tests
    # ==========================================================================
    
    def test_missing_citations_adds_warning(self, validator, sample_analysis, allow_policy):
        """Test that missing citations add warnings."""
        answer = GeneratedAnswer(
            query=sample_analysis.query,
            answer_text="Our vacation policy provides 20 days of paid time off per year for full-time employees.",
            citations=[],  # No citations
            confidence_score=0.85,
            sources_used=["doc1"],
            has_citations=False,
        )
        
        validator_strict = ResponseValidator(strict_citations=True)
        result = validator_strict.validate(sample_analysis, allow_policy, answer)
        
        # Should have citation warning
        assert any("citation" in w.lower() for w in result.warnings)
    
    # ==========================================================================
    # Helper Method Tests
    # ==========================================================================
    
    def test_validate_refusal_helper(self, validator):
        """Test the validate_refusal helper method."""
        result = validator.validate_refusal(
            query="Test query",
            reason="Test reason",
            policy_name="test_policy",
        )
        
        assert result.response_type == ResponseType.REFUSAL
        assert result.refusal_reason == "Test reason"
        assert result.metadata["policy_name"] == "test_policy"
    
    def test_validate_escalation_helper(self, validator):
        """Test the validate_escalation helper method."""
        result = validator.validate_escalation(
            query="Test query",
            reason="Needs review",
            policy_name="test_policy",
        )
        
        assert result.response_type == ResponseType.ESCALATION
        assert result.escalation_reason == "Needs review"
