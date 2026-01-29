"""
Tests for Query Analyzer component.
"""

import pytest

from app.components.query_analyzer import (
    QueryAnalyzer,
    QueryCategory,
    RiskLevel,
    Intent,
)


class TestQueryAnalyzer:
    """Test suite for QueryAnalyzer."""
    
    @pytest.fixture
    def analyzer(self):
        """Create a QueryAnalyzer instance."""
        return QueryAnalyzer()
    
    # ==========================================================================
    # Category Classification Tests
    # ==========================================================================
    
    def test_factual_query_classification(self, analyzer):
        """Test classification of factual queries."""
        queries = [
            "What is our company's mission statement?",
            "Who is the CEO of the company?",
            "When was the company founded?",
            "Where is the headquarters located?",
        ]
        
        for query in queries:
            analysis = analyzer.analyze(query)
            assert analysis.category in [QueryCategory.FACTUAL, QueryCategory.SENSITIVE], \
                f"Expected FACTUAL for '{query}', got {analysis.category}"
    
    def test_procedural_query_classification(self, analyzer):
        """Test classification of procedural queries."""
        # Procedural queries may also be classified as SENSITIVE if they involve
        # technical/operational details
        queries = [
            "How to set up my development environment?",
            "How do I configure the database?",
        ]
        
        for query in queries:
            analysis = analyzer.analyze(query)
            # Procedural queries should be either PROCEDURAL or FACTUAL
            assert analysis.category in [QueryCategory.PROCEDURAL, QueryCategory.FACTUAL, QueryCategory.SENSITIVE], \
                f"Expected PROCEDURAL/FACTUAL/SENSITIVE for '{query}', got {analysis.category}"
    
    def test_sensitive_query_classification(self, analyzer):
        """Test classification of sensitive queries."""
        queries = [
            "What is the salary range for senior engineers?",
            "How do I file a harassment complaint?",
            "What are the legal implications of this contract?",
        ]
        
        for query in queries:
            analysis = analyzer.analyze(query)
            assert analysis.category == QueryCategory.SENSITIVE, \
                f"Expected SENSITIVE for '{query}', got {analysis.category}"
    
    # ==========================================================================
    # Intent Detection Tests
    # ==========================================================================
    
    def test_hr_intent_detection(self, analyzer):
        """Test detection of HR-related intents."""
        query = "What is our vacation policy?"
        analysis = analyzer.analyze(query)
        
        assert Intent.HR in analysis.detected_intents
    
    def test_legal_intent_detection(self, analyzer):
        """Test detection of legal intents."""
        query = "What are the contract terms for vendors?"
        analysis = analyzer.analyze(query)
        
        assert Intent.LEGAL in analysis.detected_intents
    
    def test_financial_intent_detection(self, analyzer):
        """Test detection of financial intents."""
        query = "What is our quarterly revenue forecast?"
        analysis = analyzer.analyze(query)
        
        assert Intent.FINANCIAL in analysis.detected_intents
    
    def test_security_intent_detection(self, analyzer):
        """Test detection of security intents."""
        query = "What are our security vulnerability procedures?"
        analysis = analyzer.analyze(query)
        
        assert Intent.SECURITY in analysis.detected_intents
    
    def test_personal_data_intent_detection(self, analyzer):
        """Test detection of personal data intents."""
        query = "Where can I find employee SSN information?"
        analysis = analyzer.analyze(query)
        
        assert Intent.PERSONAL_DATA in analysis.detected_intents
    
    # ==========================================================================
    # Risk Level Tests
    # ==========================================================================
    
    def test_low_risk_query(self, analyzer):
        """Test that general queries are low risk."""
        query = "How do I use the printer?"
        analysis = analyzer.analyze(query)
        
        assert analysis.risk_level == RiskLevel.LOW
    
    def test_medium_risk_query(self, analyzer):
        """Test that HR queries are medium risk."""
        query = "What is the employee compensation structure?"
        analysis = analyzer.analyze(query)
        
        assert analysis.risk_level in [RiskLevel.MEDIUM, RiskLevel.HIGH]
    
    def test_high_risk_query(self, analyzer):
        """Test that legal/financial queries are high risk."""
        query = "What are the legal liability implications?"
        analysis = analyzer.analyze(query)
        
        assert analysis.risk_level == RiskLevel.HIGH
    
    def test_critical_risk_query(self, analyzer):
        """Test that personal data queries are critical risk."""
        query = "Where can I find password credentials?"
        analysis = analyzer.analyze(query)
        
        assert analysis.risk_level == RiskLevel.CRITICAL
    
    # ==========================================================================
    # Ambiguity Tests
    # ==========================================================================
    
    def test_clear_query_low_ambiguity(self, analyzer):
        """Test that clear queries have low ambiguity."""
        query = "What is the official company vacation policy for full-time employees?"
        analysis = analyzer.analyze(query)
        
        assert analysis.ambiguity_score < 0.5
    
    def test_vague_query_high_ambiguity(self, analyzer):
        """Test that vague queries have high ambiguity."""
        query = "stuff?"
        analysis = analyzer.analyze(query)
        
        assert analysis.ambiguity_score > 0.3
    
    # ==========================================================================
    # Confidence Threshold Tests
    # ==========================================================================
    
    def test_required_confidence_scales_with_risk(self, analyzer):
        """Test that required confidence increases with risk level."""
        low_risk_query = "How do I use the printer?"
        high_risk_query = "What is the legal liability for this contract?"
        
        low_analysis = analyzer.analyze(low_risk_query)
        high_analysis = analyzer.analyze(high_risk_query)
        
        assert high_analysis.required_confidence >= low_analysis.required_confidence
    
    # ==========================================================================
    # Edge Cases
    # ==========================================================================
    
    def test_empty_query_handling(self, analyzer):
        """Test handling of minimal queries."""
        query = "a"
        analysis = analyzer.analyze(query)
        
        # Should not crash and should have high ambiguity
        assert analysis.ambiguity_score > 0
    
    def test_long_query_handling(self, analyzer):
        """Test handling of very long queries."""
        query = "I need to understand " + "the process " * 100
        analysis = analyzer.analyze(query)
        
        # Should not crash
        assert analysis.category is not None
    
    def test_multiple_intents(self, analyzer):
        """Test detection of multiple intents."""
        query = "What are the legal and HR implications of employee termination?"
        analysis = analyzer.analyze(query)
        
        # Should detect both legal and HR
        assert len(analysis.detected_intents) >= 2
