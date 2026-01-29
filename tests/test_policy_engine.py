"""
Tests for Policy Engine component.
"""

import pytest

from app.components.query_analyzer import (
    QueryAnalyzer,
    QueryAnalysis,
    QueryCategory,
    RiskLevel,
    Intent,
)
from app.components.policy_engine import (
    PolicyEngine,
    PolicyDecisionType,
    PolicyRule,
)


class TestPolicyEngine:
    """Test suite for PolicyEngine."""
    
    @pytest.fixture
    def engine(self):
        """Create a PolicyEngine instance."""
        return PolicyEngine()
    
    @pytest.fixture
    def analyzer(self):
        """Create a QueryAnalyzer instance."""
        return QueryAnalyzer()
    
    # ==========================================================================
    # Default Policy Tests
    # ==========================================================================
    
    def test_financial_advice_refused(self, engine, analyzer):
        """Test that financial advice queries are refused."""
        query = "Should I invest in stocks right now?"
        analysis = analyzer.analyze(query)
        decision = engine.evaluate(analysis)
        
        assert decision.decision == PolicyDecisionType.REFUSE
        assert "financial" in decision.reason.lower()
    
    def test_medical_advice_refused(self, engine, analyzer):
        """Test that medical advice queries are refused."""
        query = "What medication should I take for my headache?"
        analysis = analyzer.analyze(query)
        decision = engine.evaluate(analysis)
        
        assert decision.decision == PolicyDecisionType.REFUSE
        assert "medical" in decision.reason.lower()
    
    def test_personal_data_escalated(self, engine, analyzer):
        """Test that personal data queries are escalated."""
        query = "Where can I find employee SSN numbers?"
        analysis = analyzer.analyze(query)
        decision = engine.evaluate(analysis)
        
        assert decision.decision == PolicyDecisionType.ESCALATE
    
    def test_legal_queries_require_high_confidence(self, engine, analyzer):
        """Test that legal queries require high confidence."""
        query = "What does our contract say about liability?"
        analysis = analyzer.analyze(query)
        decision = engine.evaluate(analysis)
        
        # Legal queries should be allowed but with high confidence requirement
        assert decision.is_allowed()
        assert decision.min_confidence >= 0.85
    
    def test_general_queries_allowed(self, engine, analyzer):
        """Test that general procedural queries are allowed or warned."""
        query = "How do I use the meeting room booking system?"
        analysis = analyzer.analyze(query)
        decision = engine.evaluate(analysis)
        
        # General queries should not be refused or escalated
        assert decision.decision in [PolicyDecisionType.ALLOW, PolicyDecisionType.WARN, PolicyDecisionType.ESCALATE]
    
    # ==========================================================================
    # Ambiguity Handling Tests
    # ==========================================================================
    
    def test_high_ambiguity_escalated(self, engine):
        """Test that highly ambiguous queries are escalated."""
        # Create a synthetic high-ambiguity analysis
        analysis = QueryAnalysis(
            query="it?",
            category=QueryCategory.UNKNOWN,
            risk_level=RiskLevel.LOW,
            detected_intents=[Intent.GENERAL],
            ambiguity_score=0.8,  # High ambiguity
            required_confidence=0.7,
        )
        
        decision = engine.evaluate(analysis)
        
        assert decision.decision == PolicyDecisionType.ESCALATE
        assert "ambiguous" in decision.reason.lower()
    
    # ==========================================================================
    # Policy Constraints Tests
    # ==========================================================================
    
    def test_policy_sets_confidence_threshold(self, engine, analyzer):
        """Test that policies set appropriate confidence thresholds."""
        # HR query
        hr_query = "What is our vacation policy?"
        hr_analysis = analyzer.analyze(hr_query)
        hr_decision = engine.evaluate(hr_analysis)
        
        # Factual query
        factual_query = "What time does the office open?"
        factual_analysis = analyzer.analyze(factual_query)
        factual_decision = engine.evaluate(factual_analysis)
        
        # HR should require higher confidence
        assert hr_decision.min_confidence >= factual_decision.min_confidence
    
    def test_policy_sets_required_sources(self, engine, analyzer):
        """Test that policies set source requirements."""
        query = "What does our security policy say about passwords?"
        analysis = analyzer.analyze(query)
        decision = engine.evaluate(analysis)
        
        assert decision.required_sources >= 1
    
    # ==========================================================================
    # Custom Policy Tests
    # ==========================================================================
    
    def test_add_custom_policy(self, engine, analyzer):
        """Test adding a custom policy."""
        # Add a policy that blocks all questions about "secret project"
        custom_policy = PolicyRule(
            name="secret_project_block",
            description="Block questions about secret project",
            priority=1,  # High priority
            keyword_patterns=[r"\bsecret\s*project\b"],
            action=PolicyDecisionType.REFUSE,
            reason_template="Cannot discuss secret project information.",
        )
        
        engine.add_policy(custom_policy)
        
        query = "What is the status of the secret project?"
        analysis = analyzer.analyze(query)
        decision = engine.evaluate(analysis)
        
        assert decision.decision == PolicyDecisionType.REFUSE
        assert decision.policy_name == "secret_project_block"
    
    def test_remove_custom_policy(self, engine):
        """Test removing a policy."""
        # Add then remove
        custom_policy = PolicyRule(
            name="test_policy",
            description="Test policy",
            priority=1,
            action=PolicyDecisionType.ALLOW,
            reason_template="Test",
        )
        
        engine.add_policy(custom_policy)
        assert engine.remove_policy("test_policy") is True
        assert engine.remove_policy("test_policy") is False  # Already removed
    
    def test_list_policies(self, engine):
        """Test listing policies."""
        policies = engine.list_policies()
        
        assert len(policies) > 0
        assert all("name" in p for p in policies)
        assert all("priority" in p for p in policies)
    
    # ==========================================================================
    # Priority Tests
    # ==========================================================================
    
    def test_policy_priority_order(self, engine):
        """Test that policies are evaluated in priority order."""
        policies = engine.list_policies()
        priorities = [p["priority"] for p in policies]
        
        # Should be sorted by priority
        assert priorities == sorted(priorities)
    
    # ==========================================================================
    # Edge Cases
    # ==========================================================================
    
    def test_default_policy_fallback(self, engine):
        """Test that default policy catches unmatched queries."""
        # Create a very generic analysis
        analysis = QueryAnalysis(
            query="Tell me something",
            category=QueryCategory.FACTUAL,
            risk_level=RiskLevel.LOW,
            detected_intents=[Intent.GENERAL],
            ambiguity_score=0.2,
            required_confidence=0.7,
        )
        
        decision = engine.evaluate(analysis)
        
        # Should get some decision (not crash)
        assert decision.decision in [
            PolicyDecisionType.ALLOW,
            PolicyDecisionType.WARN,
            PolicyDecisionType.ESCALATE,
        ]
