"""
AI Knowledge Gatekeeper - Query Analyzer

Analyzes incoming queries to classify intent, detect risk,
and determine confidence requirements.
"""

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.logging_config import get_logger

logger = get_logger("query_analyzer")


class QueryCategory(str, Enum):
    """Classification of query types."""
    FACTUAL = "factual"           # Direct knowledge lookup
    PROCEDURAL = "procedural"     # How-to questions
    SENSITIVE = "sensitive"       # HR, legal, financial, personal
    SPECULATIVE = "speculative"   # Predictions, opinions
    UNKNOWN = "unknown"           # Could not classify


class RiskLevel(str, Enum):
    """Risk level classification."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Intent(str, Enum):
    """Detected intents in queries."""
    HR = "hr"
    LEGAL = "legal"
    FINANCIAL = "financial"
    PERSONAL_DATA = "personal_data"
    SECURITY = "security"
    MEDICAL = "medical"
    GENERAL = "general"
    PROCEDURAL = "procedural"


@dataclass
class QueryAnalysis:
    """
    Complete analysis of an incoming query.
    
    This is the output of the Query Analyzer component.
    """
    query: str
    category: QueryCategory
    risk_level: RiskLevel
    detected_intents: list[Intent]
    ambiguity_score: float  # 0.0 (clear) to 1.0 (very ambiguous)
    required_confidence: float  # Minimum confidence needed for answer
    keywords: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    
    def is_high_risk(self) -> bool:
        """Check if query is high risk or above."""
        return self.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)


class QueryAnalyzer:
    """
    Query Analyzer Component.
    
    Analyzes incoming queries to determine:
    - Query category (factual, procedural, sensitive, speculative)
    - Risk level (LOW, MEDIUM, HIGH, CRITICAL)
    - Detected intents (hr, legal, financial, etc.)
    - Ambiguity score
    - Required confidence threshold
    """
    
    # Keyword patterns for intent detection
    INTENT_PATTERNS: dict[Intent, list[str]] = {
        Intent.HR: [
            r"\b(salary|compensation|bonus|raise|promotion|termination|firing|fired)\b",
            r"\b(pto|vacation|leave|sick\s*day|maternity|paternity)\b",
            r"\b(harassment|discrimination|complaint|grievance)\b",
            r"\b(employee|hr|human\s*resources|benefits|401k|insurance)\b",
            r"\b(performance\s*review|evaluation|probation)\b",
        ],
        Intent.LEGAL: [
            r"\b(legal|lawyer|attorney|lawsuit|sue|litigation)\b",
            r"\b(contract|agreement|liability|indemnify|compliance)\b",
            r"\b(copyright|trademark|patent|intellectual\s*property|ip)\b",
            r"\b(regulation|regulatory|gdpr|hipaa|sox|pci)\b",
            r"\b(terms\s*of\s*service|privacy\s*policy|nda)\b",
        ],
        Intent.FINANCIAL: [
            r"\b(invest|investment|stock|bond|portfolio|trading)\b",
            r"\b(tax|taxes|deduction|write.?off|depreciation)\b",
            r"\b(loan|mortgage|credit|debt|interest\s*rate)\b",
            r"\b(budget|revenue|profit|loss|forecast|projections)\b",
            r"\b(financial\s*advice|retirement|pension)\b",
        ],
        Intent.PERSONAL_DATA: [
            r"\b(ssn|social\s*security|passport|driver.?s?\s*license)\b",
            r"\b(credit\s*card|bank\s*account|routing\s*number)\b",
            r"\b(password|credential|secret|api\s*key)\b",
            r"\b(personal\s*information|pii|phi)\b",
            r"\b(date\s*of\s*birth|dob|address|phone\s*number)\b",
        ],
        Intent.SECURITY: [
            r"\b(security|vulnerability|exploit|hack|breach)\b",
            r"\b(access\s*control|permission|privilege|admin)\b",
            r"\b(encryption|decrypt|certificate|ssl|tls)\b",
            r"\b(firewall|intrusion|malware|virus|phishing)\b",
            r"\b(incident|forensic|audit\s*log)\b",
        ],
        Intent.MEDICAL: [
            r"\b(medical|health|diagnosis|symptom|treatment)\b",
            r"\b(prescription|medication|drug|dosage)\b",
            r"\b(doctor|physician|hospital|clinic)\b",
            r"\b(patient|hipaa|medical\s*record)\b",
        ],
        Intent.PROCEDURAL: [
            r"\b(how\s*to|how\s*do\s*i|steps\s*to|guide|tutorial)\b",
            r"\b(process|procedure|workflow|instructions)\b",
            r"\b(setup|configure|install|deploy)\b",
        ],
    }
    
    # Category indicators
    CATEGORY_PATTERNS: dict[QueryCategory, list[str]] = {
        QueryCategory.FACTUAL: [
            r"^what\s+(is|are|was|were)\b",
            r"^who\s+(is|are|was|were)\b",
            r"^when\s+(is|are|was|were|did)\b",
            r"^where\s+(is|are|was|were)\b",
            r"\b(definition|meaning|explain)\b",
        ],
        QueryCategory.PROCEDURAL: [
            r"^how\s+(to|do|can|should)\b",
            r"^what\s+steps\b",
            r"\b(guide|tutorial|instructions)\b",
            r"\b(setup|configure|install|create)\b",
        ],
        QueryCategory.SPECULATIVE: [
            r"\b(predict|forecast|future|will\s+happen)\b",
            r"\b(should\s+i|recommend|advice|suggest)\b",
            r"\b(opinion|think|believe)\b",
            r"\b(best|worst|better|optimal)\b",
        ],
    }
    
    # Risk keywords that elevate risk level
    HIGH_RISK_KEYWORDS: list[str] = [
        "confidential", "secret", "classified", "restricted",
        "private", "sensitive", "internal only", "do not share",
    ]
    
    CRITICAL_RISK_KEYWORDS: list[str] = [
        "password", "credential", "api key", "secret key",
        "ssn", "social security", "credit card",
    ]
    
    def __init__(self, confidence_thresholds: dict[RiskLevel, float] | None = None):
        """
        Initialize the Query Analyzer.
        
        Args:
            confidence_thresholds: Optional custom confidence thresholds by risk level
        """
        self.confidence_thresholds = confidence_thresholds or {
            RiskLevel.LOW: 0.70,
            RiskLevel.MEDIUM: 0.80,
            RiskLevel.HIGH: 0.90,
            RiskLevel.CRITICAL: 0.95,
        }
    
    def analyze(self, query: str) -> QueryAnalysis:
        """
        Analyze an incoming query.
        
        Args:
            query: The user's query string
            
        Returns:
            Complete QueryAnalysis with classification and risk assessment
        """
        logger.debug("Analyzing query", query_preview=query[:100])
        
        # Normalize query
        normalized = query.lower().strip()
        
        # Detect intents
        intents = self._detect_intents(normalized)
        
        # Determine category
        category = self._classify_category(normalized, intents)
        
        # Calculate risk level
        risk_level = self._calculate_risk_level(normalized, intents, category)
        
        # Calculate ambiguity
        ambiguity_score = self._calculate_ambiguity(normalized, intents)
        
        # Determine required confidence
        required_confidence = self._get_required_confidence(risk_level, ambiguity_score)
        
        # Extract keywords
        keywords = self._extract_keywords(normalized)
        
        analysis = QueryAnalysis(
            query=query,
            category=category,
            risk_level=risk_level,
            detected_intents=intents,
            ambiguity_score=ambiguity_score,
            required_confidence=required_confidence,
            keywords=keywords,
            metadata={
                "normalized_query": normalized,
                "word_count": len(normalized.split()),
            }
        )
        
        logger.info(
            "Query analyzed",
            category=category.value,
            risk_level=risk_level.value,
            intents=[i.value for i in intents],
            ambiguity=ambiguity_score,
            required_confidence=required_confidence,
        )
        
        return analysis
    
    def _detect_intents(self, query: str) -> list[Intent]:
        """Detect all intents present in the query."""
        detected = []
        
        for intent, patterns in self.INTENT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, query, re.IGNORECASE):
                    if intent not in detected:
                        detected.append(intent)
                    break
        
        # Default to general if no specific intent detected
        if not detected:
            detected.append(Intent.GENERAL)
        
        return detected
    
    def _classify_category(
        self,
        query: str,
        intents: list[Intent]
    ) -> QueryCategory:
        """Classify the query into a category."""
        
        # Sensitive intents override other categories
        sensitive_intents = {
            Intent.HR, Intent.LEGAL, Intent.FINANCIAL,
            Intent.PERSONAL_DATA, Intent.SECURITY, Intent.MEDICAL
        }
        
        if any(intent in sensitive_intents for intent in intents):
            return QueryCategory.SENSITIVE
        
        # Check category patterns
        for category, patterns in self.CATEGORY_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, query, re.IGNORECASE):
                    return category
        
        # Default based on intent
        if Intent.PROCEDURAL in intents:
            return QueryCategory.PROCEDURAL
        
        return QueryCategory.FACTUAL
    
    def _calculate_risk_level(
        self,
        query: str,
        intents: list[Intent],
        category: QueryCategory
    ) -> RiskLevel:
        """Calculate the risk level of the query."""
        
        # Check for critical keywords
        for keyword in self.CRITICAL_RISK_KEYWORDS:
            if keyword in query:
                return RiskLevel.CRITICAL
        
        # Check for high risk keywords
        for keyword in self.HIGH_RISK_KEYWORDS:
            if keyword in query:
                return RiskLevel.HIGH
        
        # Risk based on intents
        critical_intents = {Intent.PERSONAL_DATA, Intent.SECURITY}
        high_risk_intents = {Intent.LEGAL, Intent.FINANCIAL, Intent.MEDICAL}
        medium_risk_intents = {Intent.HR}
        
        if any(intent in critical_intents for intent in intents):
            return RiskLevel.CRITICAL
        
        if any(intent in high_risk_intents for intent in intents):
            return RiskLevel.HIGH
        
        if any(intent in medium_risk_intents for intent in intents):
            return RiskLevel.MEDIUM
        
        # Sensitive category elevates risk
        if category == QueryCategory.SENSITIVE:
            return RiskLevel.MEDIUM
        
        # Speculative questions are medium risk
        if category == QueryCategory.SPECULATIVE:
            return RiskLevel.MEDIUM
        
        return RiskLevel.LOW
    
    def _calculate_ambiguity(self, query: str, intents: list[Intent]) -> float:
        """
        Calculate how ambiguous the query is.
        
        Returns a score from 0.0 (very clear) to 1.0 (very ambiguous).
        """
        ambiguity = 0.0
        
        # Short queries are more ambiguous
        word_count = len(query.split())
        if word_count < 3:
            ambiguity += 0.3
        elif word_count < 5:
            ambiguity += 0.1
        
        # Multiple intents increase ambiguity
        if len(intents) > 2:
            ambiguity += 0.2
        elif len(intents) > 1:
            ambiguity += 0.1
        
        # Vague words increase ambiguity
        vague_words = ["something", "stuff", "thing", "it", "that", "this"]
        for word in vague_words:
            if word in query:
                ambiguity += 0.1
        
        # Questions without clear structure
        if not any(query.startswith(w) for w in ["what", "how", "when", "where", "who", "why"]):
            if "?" in query:
                ambiguity += 0.1
        
        return min(ambiguity, 1.0)
    
    def _get_required_confidence(
        self,
        risk_level: RiskLevel,
        ambiguity_score: float
    ) -> float:
        """Determine the minimum confidence required to answer."""
        base_confidence = self.confidence_thresholds[risk_level]
        
        # Increase required confidence for ambiguous queries
        if ambiguity_score > 0.5:
            base_confidence = min(base_confidence + 0.1, 0.99)
        
        return base_confidence
    
    def _extract_keywords(self, query: str) -> list[str]:
        """Extract important keywords from the query."""
        # Remove common stop words
        stop_words = {
            "a", "an", "the", "is", "are", "was", "were", "be", "been",
            "being", "have", "has", "had", "do", "does", "did", "will",
            "would", "could", "should", "may", "might", "can", "to", "of",
            "in", "for", "on", "with", "at", "by", "from", "as", "into",
            "through", "during", "before", "after", "above", "below",
            "between", "under", "again", "further", "then", "once", "here",
            "there", "when", "where", "why", "how", "all", "each", "few",
            "more", "most", "other", "some", "such", "no", "nor", "not",
            "only", "own", "same", "so", "than", "too", "very", "just",
            "and", "but", "if", "or", "because", "until", "while", "about",
            "what", "which", "who", "whom", "this", "that", "these", "those",
            "i", "me", "my", "myself", "we", "our", "ours", "you", "your",
            "he", "she", "it", "they", "them", "his", "her", "its", "their",
        }
        
        words = re.findall(r'\b[a-z]+\b', query)
        keywords = [w for w in words if w not in stop_words and len(w) > 2]
        
        return list(set(keywords))[:10]  # Limit to 10 keywords
