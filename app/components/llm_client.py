"""
AI Knowledge Gatekeeper - LLM Client

OpenRouter API client for LLM interactions.
Supports DeepSeek, GPT, Claude, and other models via OpenRouter.
"""

import json
from dataclasses import dataclass
from typing import Any

try:
    import httpx
    from openai import AsyncOpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    AsyncOpenAI = None

from app.config import settings
from app.logging_config import get_logger

logger = get_logger("llm_client")


@dataclass
class LLMResponse:
    """Response from LLM."""
    content: str
    model: str
    usage: dict[str, int]
    finish_reason: str
    raw_response: dict[str, Any] | None = None


class LLMClient:
    """
    LLM Client using OpenRouter API.
    
    OpenRouter provides access to multiple LLM providers
    (OpenAI, Anthropic, DeepSeek, etc.) through a unified API.
    """
    
    # System prompt for the Gatekeeper
    GATEKEEPER_SYSTEM_PROMPT = """You are the Answer Engine for the AI Knowledge Gatekeeper system.

Your role is to generate accurate, grounded responses based ONLY on the provided source documents.

STRICT RULES:
1. ONLY use information from the provided sources
2. ALWAYS cite sources for every factual claim using [Source: document_title]
3. NEVER extrapolate or guess beyond what sources say
4. If sources don't contain the answer, say "The provided sources do not contain this information"
5. Be concise and direct
6. If sources conflict, acknowledge the conflict
7. Always indicate confidence level in your response

OUTPUT FORMAT:
Respond in JSON format with this structure:
{
    "answer": "Your response text with [Source: title] citations",
    "citations": [{"source_id": "...", "source_title": "...", "relevant_text": "..."}],
    "confidence": 0.0-1.0,
    "extrapolation_detected": true/false,
    "warnings": ["any warnings about the response"],
    "unanswerable_reason": "reason if cannot answer, null otherwise"
}"""
    
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ):
        """
        Initialize the LLM client.
        
        Args:
            api_key: OpenRouter API key
            base_url: OpenRouter base URL
            model: Model to use (e.g., "deepseek/deepseek-chat")
        """
        self.api_key = api_key or settings.openrouter_api_key
        self.base_url = base_url or settings.openrouter_base_url
        self.model = model or settings.llm_model
        
        self._client = None
        
        if not self.api_key:
            logger.warning("No OpenRouter API key configured")
        
        if OPENAI_AVAILABLE and AsyncOpenAI is not None:
            # Initialize OpenAI-compatible client
            self._client = AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
            )
            
            logger.info(
                "LLM client initialized",
                model=self.model,
                base_url=self.base_url,
            )
        else:
            logger.warning(
                "OpenAI client not available - LLM features disabled"
            )
    
    async def generate_answer(
        self,
        query: str,
        sources: list[dict[str, Any]],
        context: dict[str, Any] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2000,
    ) -> LLMResponse:
        """
        Generate an answer using the LLM.
        
        Args:
            query: User's query
            sources: List of source documents
            context: Additional context
            temperature: Sampling temperature (lower = more focused)
            max_tokens: Maximum response tokens
            
        Returns:
            LLM response
        """
        # Format sources for the prompt
        sources_text = self._format_sources(sources)
        
        # Build the user prompt
        user_prompt = f"""Query: {query}

Available Sources:
{sources_text}

Additional Context:
- Query Category: {context.get('category', 'unknown') if context else 'unknown'}
- Risk Level: {context.get('risk_level', 'unknown') if context else 'unknown'}
- Required Confidence: {context.get('required_confidence', 0.7) if context else 0.7}

Generate a grounded response based ONLY on the provided sources. Follow the JSON output format strictly."""
        
        logger.debug(
            "Generating LLM response",
            query_preview=query[:50],
            sources_count=len(sources),
        )
        
        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.GATEKEEPER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            
            content = response.choices[0].message.content or ""
            
            logger.info(
                "LLM response generated",
                model=response.model,
                tokens_used=response.usage.total_tokens if response.usage else 0,
            )
            
            return LLMResponse(
                content=content,
                model=response.model,
                usage={
                    "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                    "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                    "total_tokens": response.usage.total_tokens if response.usage else 0,
                },
                finish_reason=response.choices[0].finish_reason or "unknown",
            )
            
        except Exception as e:
            logger.error(
                "LLM generation failed",
                error=str(e),
                error_type=type(e).__name__,
            )
            raise
    
    async def analyze_query(
        self,
        query: str,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """
        Use LLM to help analyze a complex query.
        
        This is a supplementary analysis for edge cases
        where rule-based analysis is insufficient.
        
        Args:
            query: Query to analyze
            temperature: Sampling temperature
            
        Returns:
            Analysis results
        """
        analysis_prompt = f"""Analyze this query for the AI Knowledge Gatekeeper:

Query: {query}

Provide analysis in JSON format:
{{
    "primary_intent": "the main intent of the query",
    "secondary_intents": ["any secondary intents"],
    "sensitive_topics": ["list any sensitive topics: hr, legal, financial, medical, security, personal_data"],
    "ambiguity_level": "low/medium/high",
    "recommended_sources": ["types of sources that would help answer this"],
    "potential_risks": ["any risks in answering this query"]
}}"""
        
        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "user", "content": analysis_prompt},
                ],
                temperature=temperature,
                max_tokens=500,
                response_format={"type": "json_object"},
            )
            
            content = response.choices[0].message.content or "{}"
            return json.loads(content)
            
        except Exception as e:
            logger.warning(
                "Query analysis via LLM failed",
                error=str(e),
            )
            return {}
    
    def _format_sources(self, sources: list[dict[str, Any]]) -> str:
        """Format sources for the LLM prompt."""
        formatted = []
        
        for i, source in enumerate(sources, 1):
            formatted.append(f"""
--- Source {i} ---
ID: {source.get('document_id', 'unknown')}
Title: {source.get('title', 'Untitled')}
Type: {source.get('source_type', 'unknown')}
Authority Score: {source.get('authority_score', 0.5):.2f}
Content:
{source.get('content', '')}
---""")
        
        return "\n".join(formatted)
    
    async def health_check(self) -> bool:
        """Check if the LLM service is available."""
        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": "Hello"}],
                max_tokens=5,
            )
            return bool(response.choices)
        except Exception as e:
            logger.warning("LLM health check failed", error=str(e))
            return False


# Singleton instance
_llm_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    """Get or create the LLM client singleton."""
    global _llm_client
    
    if _llm_client is None:
        _llm_client = LLMClient()
    
    return _llm_client
