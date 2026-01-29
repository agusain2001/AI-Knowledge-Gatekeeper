"""
Pytest configuration and fixtures.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock


@pytest.fixture
def mock_db():
    """Create a mock database session."""
    db = AsyncMock()
    db.execute = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    return db


@pytest.fixture
def mock_vector_store():
    """Create a mock vector store."""
    vs = MagicMock()
    vs.search = MagicMock(return_value=[])
    vs.add_document = MagicMock(return_value="emb_123")
    vs.delete_document = MagicMock(return_value=True)
    vs.count = MagicMock(return_value=0)
    return vs


@pytest.fixture
def mock_llm_client():
    """Create a mock LLM client."""
    from app.components.llm_client import LLMResponse
    
    llm = AsyncMock()
    llm.generate_answer = AsyncMock(return_value=LLMResponse(
        content='{"answer": "Test answer", "citations": [], "confidence": 0.8}',
        model="test-model",
        usage={"total_tokens": 100},
        finish_reason="stop",
    ))
    return llm
