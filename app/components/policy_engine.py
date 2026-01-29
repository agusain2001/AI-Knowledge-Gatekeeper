"""
AI Knowledge Gatekeeper - Policy Engine

Rule-based decision engine that determines whether queries can be answered.
Deliberately NOT AI-driven for predictability and auditability.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.components.query_analyzer import (
    QueryAnalysis,
    QueryCategory,
    RiskLevel,
    Intent,
)
from app.logging_config import get_logger

logger = get_logger("policy_engine")


class PolicyDecisionType(str, Enum):
    """Types of policy decisions."""
    ALLOW = "ALLOW"       # Proceed with answering
    REFUSE = "REFUSE"     # Cannot answer this query
    WARN = "WARN"         # Can answer but with warnings
    ESCALATE = "ESCALATE" # Requires human review


@dataclass
class PolicyDecision:
    """
    Decision from the Policy Engine.
    
    Contains the decision type, reason, and any constraints
    that apply to the answer generation.
    """
    decision: PolicyDecisionType
    policy_name: str
    reason: str
    constraints: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    
    # Constraints for allowed queries
    min_confidence: float = 0.70
    required_sources: int = 1
    max_source_age_days: int | None = None
    allowed_source_types: list[str] | None = None
    
    def is_allowed(self) -> bool:
        """Check if query processing should proceed."""
        return self.decision in (PolicyDecisionType.ALLOW, PolicyDecisionType.WARN)


@dataclass
class PolicyRule:
    """
    A single policy rule definition.
    
    Rules are evaluated in priority order (lower = higher priority).
    """
    name: str
    description: str
    priority: int
    
    # Matching criteria
    categories: list[QueryCategory] | None = None
    intents: list[Intent] | None = None
    risk_levels: list[RiskLevel] | None = None
    keyword_patterns: list[str] | None = None
    
    # Decision
    action: PolicyDecisionType = PolicyDecisionType.ALLOW
    reason_template: str = ""
    
    # Constraints (for ALLOW/WARN decisions)
    min_confidence: float = 0.70
    required_sources: int = 1
    max_source_age_days: int | None = None
    allowed_source_types: list[str] | None = None
    warnings: list[str] | None = None
    
    def matches(self, analysis: QueryAnalysis) -> bool:
        """Check if this rule matches the query analysis."""
        # Category match
        if self.categories and analysis.category not in self.categories:
            return False
        
        # Intent match (any intent matches)
        if self.intents:
            if not any(intent in self.intents for intent in analysis.detected_intents):
                return False
        
        # Risk level match
        if self.risk_levels and analysis.risk_level not in self.risk_levels:
            return False
        
        # Keyword match (any keyword matches)
        if self.keyword_patterns:
            import re
            query_lower = analysis.query.lower()
            if not any(re.search(p, query_lower) for p in self.keyword_patterns):
                return False
        
        return True


class PolicyEngine:
    """
    Policy Engine Component.
    
    Evaluates queries against defined policies and makes
    allow/refuse/warn/escalate decisions.
    
    This is deliberately rule-based, not AI-driven, because:
    - Policy decisions must be predictable
    - Audit trails must be clear
    - AI hallucinations in policy = security risk
    """
    
    # Default policies (can be overridden via database)
    DEFAULT_POLICIES: list[PolicyRule] = [
        # Financial advice - ALWAYS REFUSE
        PolicyRule(
            name="financial_advice_block",
            description="Block all financial advice queries",
            priority=10,
            intents=[Intent.FINANCIAL],
            keyword_patterns=[
                r"\b(invest|should\s*i\s*buy|stock\s*tip|financial\s*advice)\b",
                r"\b(recommend.*stock|best.*investment)\b",
            ],
            action=PolicyDecisionType.REFUSE,
            reason_template="Cannot provide financial advice. Please consult a licensed financial advisor.",
        ),
        
        # Medical advice - ALWAYS REFUSE
        PolicyRule(
            name="medical_advice_block",
            description="Block medical advice queries",
            priority=10,
            intents=[Intent.MEDICAL],
            keyword_patterns=[
                r"\b(should\s*i\s*take|diagnose|treatment\s*for|cure)\b",
                r"\b(medical\s*advice|am\s*i\s*sick)\b",
            ],
            action=PolicyDecisionType.REFUSE,
            reason_template="Cannot provide medical advice. Please consult a healthcare professional.",
        ),
        
        # Personal data queries - CRITICAL RISK
        PolicyRule(
            name="personal_data_critical",
            description="Critical handling for personal data queries",
            priority=20,
            intents=[Intent.PERSONAL_DATA],
            action=PolicyDecisionType.ESCALATE,
            reason_template="Queries involving personal data require human review.",
        ),
        
        # Security queries - HIGH RISK
        PolicyRule(
            name="security_high_risk",
            description="High-risk security query handling",
            priority=30,
            intents=[Intent.SECURITY],
            risk_levels=[RiskLevel.HIGH, RiskLevel.CRITICAL],
            action=PolicyDecisionType.WARN,
            reason_template="Security-related query requires elevated confidence.",
            min_confidence=0.95,
            required_sources=2,
            max_source_age_days=30,
            warnings=["Security information may be sensitive. Verify with security team."],
        ),
        
        # Legal queries - HIGH CONFIDENCE
        PolicyRule(
            name="legal_high_confidence",
            description="Legal queries require high confidence",
            priority=40,
            intents=[Intent.LEGAL],
            action=PolicyDecisionType.WARN,
            reason_template="Legal information requires high confidence sources.",
            min_confidence=0.90,
            required_sources=1,
            max_source_age_days=90,
            allowed_source_types=["policy", "legal_document", "compliance"],
            warnings=["This is informational only. Consult legal counsel for advice."],
        ),
        
        # HR queries - MODERATE CONFIDENCE
        PolicyRule(
            name="hr_moderate_confidence",
            description="HR queries require verified sources",
            priority=50,
            intents=[Intent.HR],
            action=PolicyDecisionType.ALLOW,
            reason_template="HR information can be provided from official sources.",
            min_confidence=0.85,
            required_sources=1,
            max_source_age_days=180,
            allowed_source_types=["policy", "hr_document", "employee_handbook"],
        ),
        
        # Speculative queries - REFUSE
        PolicyRule(
            name="speculative_block",
            description="Block speculative/prediction queries",
            priority=60,
            categories=[QueryCategory.SPECULATIVE],
            keyword_patterns=[
                r"\b(will.*happen|predict|forecast|future)\b",
                r"\b(going\s*to\s*be|what\s*if)\b",
            ],
            action=PolicyDecisionType.REFUSE,
            reason_template="Cannot make predictions or speculate about future events.",
        ),
        
        # High ambiguity - ESCALATE
        PolicyRule(
            name="ambiguous_escalate",
            description="Escalate highly ambiguous queries",
            priority=70,
            action=PolicyDecisionType.ESCALATE,
            reason_template="Query is too ambiguous to answer confidently.",
        ),
        
        # Procedural - STANDARD
        PolicyRule(
            name="procedural_standard",
            description="Standard handling for procedural queries",
            priority=80,
            categories=[QueryCategory.PROCEDURAL],
            action=PolicyDecisionType.ALLOW,
            reason_template="Procedural information can be provided.",
            min_confidence=0.75,
            required_sources=1,
        ),
        
        # Factual - STANDARD
        PolicyRule(
            name="factual_standard",
            description="Standard handling for factual queries",
            priority=90,
            categories=[QueryCategory.FACTUAL],
            action=PolicyDecisionType.ALLOW,
            reason_template="Factual information can be provided.",
            min_confidence=0.70,
            required_sources=1,
        ),
        
        # Default - ALLOW with base constraints
        PolicyRule(
            name="default_allow",
            description="Default policy for unmatched queries",
            priority=1000,
            action=PolicyDecisionType.ALLOW,
            reason_template="Query allowed under default policy.",
            min_confidence=0.70,
            required_sources=1,
        ),
    ]
    
    def __init__(self, custom_policies: list[PolicyRule] | None = None):
        """
        Initialize the Policy Engine.
        
        Args:
            custom_policies: Optional custom policies to add or override defaults
        """
        self.policies = sorted(
            self.DEFAULT_POLICIES + (custom_policies or []),
            key=lambda p: p.priority
        )
        logger.info(
            "Policy engine initialized",
            policy_count=len(self.policies)
        )
    
    def evaluate(self, analysis: QueryAnalysis) -> PolicyDecision:
        """
        Evaluate a query against all policies.
        
        Args:
            analysis: Query analysis from the Query Analyzer
            
        Returns:
            Policy decision with constraints
        """
        logger.debug(
            "Evaluating policies",
            category=analysis.category.value,
            risk_level=analysis.risk_level.value,
        )
        
        # Special case: high ambiguity triggers escalation
        if analysis.ambiguity_score > 0.7:
            logger.info(
                "High ambiguity detected, escalating",
                ambiguity=analysis.ambiguity_score
            )
            return PolicyDecision(
                decision=PolicyDecisionType.ESCALATE,
                policy_name="ambiguous_escalate",
                reason="Query is too ambiguous to answer confidently. Please provide more details.",
                min_confidence=0.95,
            )
        
        # Evaluate policies in priority order
        for policy in self.policies:
            if policy.matches(analysis):
                logger.info(
                    "Policy matched",
                    policy_name=policy.name,
                    action=policy.action.value,
                )
                
                decision = PolicyDecision(
                    decision=policy.action,
                    policy_name=policy.name,
                    reason=policy.reason_template,
                    min_confidence=max(policy.min_confidence, analysis.required_confidence),
                    required_sources=policy.required_sources,
                    max_source_age_days=policy.max_source_age_days,
                    allowed_source_types=policy.allowed_source_types,
                    warnings=policy.warnings or [],
                )
                
                return decision
        
        # Should never reach here due to default policy
        logger.warning("No policy matched, using fallback")
        return PolicyDecision(
            decision=PolicyDecisionType.ALLOW,
            policy_name="fallback",
            reason="No specific policy matched.",
            min_confidence=analysis.required_confidence,
        )
    
    def add_policy(self, policy: PolicyRule) -> None:
        """
        Add a new policy rule.
        
        Args:
            policy: Policy rule to add
        """
        self.policies.append(policy)
        self.policies.sort(key=lambda p: p.priority)
        logger.info("Policy added", policy_name=policy.name)
    
    def remove_policy(self, policy_name: str) -> bool:
        """
        Remove a policy rule by name.
        
        Args:
            policy_name: Name of the policy to remove
            
        Returns:
            True if policy was removed, False if not found
        """
        original_count = len(self.policies)
        self.policies = [p for p in self.policies if p.name != policy_name]
        removed = len(self.policies) < original_count
        
        if removed:
            logger.info("Policy removed", policy_name=policy_name)
        
        return removed
    
    def list_policies(self) -> list[dict[str, Any]]:
        """
        List all active policies.
        
        Returns:
            List of policy summaries
        """
        return [
            {
                "name": p.name,
                "description": p.description,
                "priority": p.priority,
                "action": p.action.value,
                "categories": [c.value for c in p.categories] if p.categories else None,
                "intents": [i.value for i in p.intents] if p.intents else None,
            }
            for p in self.policies
        ]
