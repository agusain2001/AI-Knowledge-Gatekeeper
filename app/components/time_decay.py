"""
AI Knowledge Gatekeeper - Time Decay Module

Implements time-based confidence decay for source freshness.
Older sources receive lower confidence scores.
"""

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Any

from app.config import settings
from app.logging_config import get_logger

logger = get_logger("time_decay")


class DecayModel(str, Enum):
    """Decay models for time-based confidence reduction."""
    LINEAR = "linear"          # Confidence decreases linearly over time
    EXPONENTIAL = "exponential"  # Confidence decreases exponentially
    STEP = "step"              # Confidence drops at specific intervals
    NONE = "none"              # No decay applied


@dataclass
class DecayConfig:
    """Configuration for time decay."""
    model: DecayModel = DecayModel.EXPONENTIAL
    half_life_days: int = 180  # For exponential: time for confidence to halve
    max_age_days: int = 365    # Maximum age before source is considered stale
    min_confidence: float = 0.1  # Minimum confidence floor
    
    # Step decay thresholds (days, multiplier)
    step_thresholds: list[tuple[int, float]] = None
    
    def __post_init__(self):
        if self.step_thresholds is None:
            self.step_thresholds = [
                (30, 1.0),    # < 30 days: full confidence
                (90, 0.9),    # 30-90 days: 90%
                (180, 0.7),   # 90-180 days: 70%
                (365, 0.5),   # 180-365 days: 50%
            ]


@dataclass
class DecayResult:
    """Result of time decay calculation."""
    original_confidence: float
    decayed_confidence: float
    decay_factor: float
    age_days: int
    is_stale: bool
    decay_model: DecayModel
    warnings: list[str]


class TimeDecay:
    """
    Time-based confidence decay calculator.
    
    Reduces confidence scores based on document age to ensure
    answers prioritize fresh information.
    """
    
    def __init__(self, config: DecayConfig | None = None):
        """Initialize with decay configuration."""
        self.config = config or DecayConfig()
        
        logger.info(
            "Time decay initialized",
            model=self.config.model.value,
            half_life_days=self.config.half_life_days,
            max_age_days=self.config.max_age_days,
        )
    
    def calculate_decay(
        self,
        original_confidence: float,
        document_date: datetime,
        reference_date: datetime | None = None,
    ) -> DecayResult:
        """
        Calculate decayed confidence based on document age.
        
        Args:
            original_confidence: The original confidence score (0.0-1.0)
            document_date: When the document was created/updated
            reference_date: Reference point for age calculation (default: now)
            
        Returns:
            DecayResult with decayed confidence and metadata
        """
        if reference_date is None:
            reference_date = datetime.now(timezone.utc)
        
        # Ensure timezone awareness
        if document_date.tzinfo is None:
            document_date = document_date.replace(tzinfo=timezone.utc)
        if reference_date.tzinfo is None:
            reference_date = reference_date.replace(tzinfo=timezone.utc)
        
        # Calculate age in days
        age = reference_date - document_date
        age_days = max(0, age.days)
        
        warnings = []
        
        # Check if document is stale
        is_stale = age_days > self.config.max_age_days
        if is_stale:
            warnings.append(f"Document is {age_days} days old (max: {self.config.max_age_days})")
        
        # Calculate decay factor based on model
        if self.config.model == DecayModel.NONE:
            decay_factor = 1.0
        elif self.config.model == DecayModel.LINEAR:
            decay_factor = self._linear_decay(age_days)
        elif self.config.model == DecayModel.EXPONENTIAL:
            decay_factor = self._exponential_decay(age_days)
        elif self.config.model == DecayModel.STEP:
            decay_factor = self._step_decay(age_days)
        else:
            decay_factor = 1.0
        
        # Apply decay with minimum floor
        decayed_confidence = max(
            self.config.min_confidence,
            original_confidence * decay_factor
        )
        
        # Additional warning for low confidence
        if decayed_confidence < 0.5 and original_confidence >= 0.5:
            warnings.append("Confidence reduced below 50% due to age")
        
        return DecayResult(
            original_confidence=original_confidence,
            decayed_confidence=decayed_confidence,
            decay_factor=decay_factor,
            age_days=age_days,
            is_stale=is_stale,
            decay_model=self.config.model,
            warnings=warnings,
        )
    
    def _linear_decay(self, age_days: int) -> float:
        """Linear decay from 1.0 to min_confidence over max_age_days."""
        if age_days >= self.config.max_age_days:
            return self.config.min_confidence
        
        progress = age_days / self.config.max_age_days
        return 1.0 - (progress * (1.0 - self.config.min_confidence))
    
    def _exponential_decay(self, age_days: int) -> float:
        """Exponential decay with configurable half-life."""
        import math
        
        # Calculate decay constant from half-life
        # f(t) = e^(-λt), where λ = ln(2) / half_life
        decay_constant = math.log(2) / self.config.half_life_days
        
        return math.exp(-decay_constant * age_days)
    
    def _step_decay(self, age_days: int) -> float:
        """Step-wise decay at specific thresholds."""
        decay_factor = 1.0
        
        for threshold_days, multiplier in sorted(self.config.step_thresholds):
            if age_days >= threshold_days:
                decay_factor = multiplier
        
        return decay_factor
    
    def apply_to_sources(
        self,
        sources: list[dict[str, Any]],
        date_field: str = "updated_at",
    ) -> list[dict[str, Any]]:
        """
        Apply time decay to a list of sources.
        
        Args:
            sources: List of source dictionaries
            date_field: Field name containing the document date
            
        Returns:
            Sources with updated confidence scores
        """
        updated_sources = []
        
        for source in sources:
            source_copy = source.copy()
            
            doc_date = source.get(date_field)
            original_conf = source.get("confidence_score", source.get("similarity_score", 0.5))
            
            if doc_date:
                if isinstance(doc_date, str):
                    doc_date = datetime.fromisoformat(doc_date.replace("Z", "+00:00"))
                
                decay_result = self.calculate_decay(original_conf, doc_date)
                
                source_copy["original_confidence"] = original_conf
                source_copy["confidence_score"] = decay_result.decayed_confidence
                source_copy["decay_factor"] = decay_result.decay_factor
                source_copy["age_days"] = decay_result.age_days
                source_copy["is_stale"] = decay_result.is_stale
                
                if decay_result.warnings:
                    existing_warnings = source_copy.get("warnings", [])
                    source_copy["warnings"] = existing_warnings + decay_result.warnings
            
            updated_sources.append(source_copy)
        
        return updated_sources


# Singleton instance
_time_decay: TimeDecay | None = None


def get_time_decay() -> TimeDecay:
    """Get or create the time decay singleton."""
    global _time_decay
    
    if _time_decay is None:
        _time_decay = TimeDecay()
    
    return _time_decay
