"""
AI Knowledge Gatekeeper - Configuration

Centralized configuration using Pydantic Settings.
All configuration is loaded from environment variables.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # ==========================================================================
    # API KEYS
    # ==========================================================================
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "deepseek/deepseek-chat"
    
    # ==========================================================================
    # DATABASE
    # ==========================================================================
    database_url: str = "postgresql+asyncpg://gatekeeper:gatekeeper_secret@localhost:5432/gatekeeper_db"
    
    # ==========================================================================
    # VECTOR DATABASE (ChromaDB)
    # ==========================================================================
    chroma_persist_directory: str = "./chroma_data"
    chroma_collection_name: str = "knowledge_base"
    
    # ==========================================================================
    # SECURITY
    # ==========================================================================
    secret_key: str = "your-super-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    
    # ==========================================================================
    # GATEKEEPER CONFIGURATION
    # ==========================================================================
    # Confidence thresholds
    default_min_confidence: float = 0.70
    high_risk_min_confidence: float = 0.90
    critical_risk_min_confidence: float = 0.95
    
    # Source freshness (days)
    max_source_age_days: int = 365
    warn_source_age_days: int = 90
    
    # ==========================================================================
    # LOGGING
    # ==========================================================================
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "console"] = "json"
    
    # ==========================================================================
    # APPLICATION
    # ==========================================================================
    app_name: str = "AI Knowledge Gatekeeper"
    app_version: str = "1.0.0"
    debug: bool = False


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached application settings.
    
    Uses lru_cache to ensure settings are only loaded once.
    """
    return Settings()


# Convenience export
settings = get_settings()
