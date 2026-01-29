"""
Tests for Time Decay component.
"""

import pytest
from datetime import datetime, timezone, timedelta

from app.components.time_decay import (
    TimeDecay,
    DecayConfig,
    DecayModel,
    DecayResult,
)


class TestTimeDecay:
    """Test suite for TimeDecay."""
    
    @pytest.fixture
    def decay(self):
        """Create a TimeDecay instance with default config."""
        return TimeDecay()
    
    @pytest.fixture
    def linear_decay(self):
        """Create a TimeDecay with linear decay model."""
        config = DecayConfig(
            model=DecayModel.LINEAR,
            max_age_days=365,
            min_confidence=0.1,
        )
        return TimeDecay(config)
    
    @pytest.fixture
    def step_decay(self):
        """Create a TimeDecay with step decay model."""
        config = DecayConfig(
            model=DecayModel.STEP,
            step_thresholds=[
                (30, 1.0),
                (90, 0.8),
                (180, 0.5),
            ],
        )
        return TimeDecay(config)
    
    # ==========================================================================
    # Basic Decay Tests
    # ==========================================================================
    
    def test_no_decay_for_fresh_document(self, decay):
        """Test that fresh documents have no decay."""
        now = datetime.now(timezone.utc)
        result = decay.calculate_decay(
            original_confidence=0.9,
            document_date=now,
            reference_date=now,
        )
        
        # Fresh document should have decay factor close to 1.0
        assert result.decay_factor > 0.99
        assert result.decayed_confidence > 0.89
        assert result.age_days == 0
        assert not result.is_stale
    
    def test_decay_increases_with_age(self, decay):
        """Test that decay increases as documents age."""
        now = datetime.now(timezone.utc)
        
        # 30 days old
        result_30 = decay.calculate_decay(
            original_confidence=0.9,
            document_date=now - timedelta(days=30),
            reference_date=now,
        )
        
        # 180 days old
        result_180 = decay.calculate_decay(
            original_confidence=0.9,
            document_date=now - timedelta(days=180),
            reference_date=now,
        )
        
        # 365 days old
        result_365 = decay.calculate_decay(
            original_confidence=0.9,
            document_date=now - timedelta(days=365),
            reference_date=now,
        )
        
        # Decay should increase with age (confidence decreases)
        assert result_30.decayed_confidence > result_180.decayed_confidence
        assert result_180.decayed_confidence > result_365.decayed_confidence
    
    def test_stale_document_detection(self, decay):
        """Test that old documents are marked as stale."""
        now = datetime.now(timezone.utc)
        
        result = decay.calculate_decay(
            original_confidence=0.9,
            document_date=now - timedelta(days=400),  # Older than max_age_days
            reference_date=now,
        )
        
        assert result.is_stale
        assert len(result.warnings) > 0
    
    def test_minimum_confidence_floor(self, decay):
        """Test that confidence doesn't go below minimum."""
        now = datetime.now(timezone.utc)
        
        result = decay.calculate_decay(
            original_confidence=0.9,
            document_date=now - timedelta(days=1000),  # Very old
            reference_date=now,
        )
        
        assert result.decayed_confidence >= 0.1  # Default min_confidence
    
    # ==========================================================================
    # Linear Decay Tests
    # ==========================================================================
    
    def test_linear_decay_model(self, linear_decay):
        """Test linear decay model."""
        now = datetime.now(timezone.utc)
        
        # At half the max age, confidence should be ~55%
        result = linear_decay.calculate_decay(
            original_confidence=1.0,
            document_date=now - timedelta(days=182),  # ~half of 365
            reference_date=now,
        )
        
        assert 0.4 < result.decayed_confidence < 0.6
        assert result.decay_model == DecayModel.LINEAR
    
    # ==========================================================================
    # Step Decay Tests
    # ==========================================================================
    
    def test_step_decay_model(self, step_decay):
        """Test step decay model."""
        now = datetime.now(timezone.utc)
        
        # At 100 days (between 90 and 180), should use 0.8 multiplier
        result = step_decay.calculate_decay(
            original_confidence=1.0,
            document_date=now - timedelta(days=100),
            reference_date=now,
        )
        
        assert result.decayed_confidence == pytest.approx(0.8, abs=0.01)
        assert result.decay_model == DecayModel.STEP
    
    # ==========================================================================
    # Batch Processing Tests
    # ==========================================================================
    
    def test_apply_to_sources(self, decay):
        """Test applying decay to a list of sources."""
        now = datetime.now(timezone.utc)
        
        sources = [
            {
                "title": "Fresh Doc",
                "updated_at": now.isoformat(),
                "confidence_score": 0.9,
            },
            {
                "title": "Old Doc",
                "updated_at": (now - timedelta(days=200)).isoformat(),
                "confidence_score": 0.9,
            },
        ]
        
        updated = decay.apply_to_sources(sources)
        
        assert len(updated) == 2
        # Fresh doc should have higher confidence
        assert updated[0]["confidence_score"] > updated[1]["confidence_score"]
        # Both should have decay metadata
        assert "decay_factor" in updated[0]
        assert "age_days" in updated[1]
    
    # ==========================================================================
    # Edge Cases
    # ==========================================================================
    
    def test_no_decay_model(self):
        """Test with decay disabled."""
        config = DecayConfig(model=DecayModel.NONE)
        decay = TimeDecay(config)
        
        now = datetime.now(timezone.utc)
        result = decay.calculate_decay(
            original_confidence=0.9,
            document_date=now - timedelta(days=500),
            reference_date=now,
        )
        
        # Decay factor should be 1.0 (no decay)
        assert result.decay_factor == 1.0
        assert result.decayed_confidence == 0.9
