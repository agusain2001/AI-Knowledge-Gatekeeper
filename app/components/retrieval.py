"""
AI Knowledge Gatekeeper - Retrieval Layer

Hybrid search with access control, freshness scoring, and authority weighting.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.components.policy_engine import PolicyDecision
from app.components.query_analyzer import QueryAnalysis
from app.components.vector_store import VectorStore, get_vector_store
from app.config import settings
from app.logging_config import get_logger
from app.models.models import Document

logger = get_logger("retrieval")


@dataclass
class RetrievedSource:
    """
    A source document retrieved for answering.
    
    Includes relevance and quality scores.
    """
    document_id: str
    title: str
    content: str
    source_type: str
    
    # Scores
    similarity_score: float  # From vector search (0-1)
    authority_score: float   # From document metadata (0-1)
    freshness_score: float   # Based on document age (0-1)
    combined_score: float    # Weighted combination
    
    # Metadata
    created_at: datetime | None = None
    updated_at: datetime | None = None
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    
    # Warnings
    warnings: list[str] = field(default_factory=list)


@dataclass
class RetrievalResult:
    """
    Complete retrieval result.
    
    Contains all sources that passed access control
    and meet quality thresholds.
    """
    query: str
    sources: list[RetrievedSource]
    total_found: int
    total_used: int
    
    # Quality metrics
    best_similarity: float
    average_authority: float
    any_stale_sources: bool
    
    # Warnings
    warnings: list[str] = field(default_factory=list)
    
    def has_sufficient_sources(self, min_required: int = 1) -> bool:
        """Check if we have enough quality sources."""
        return len(self.sources) >= min_required


class RetrievalLayer:
    """
    Retrieval Layer Component.
    
    Responsible for:
    - Fetching relevant documents via hybrid search
    - Applying access control filters
    - Scoring sources by freshness and authority
    - Returning only authorized, quality sources
    """
    
    # Weights for combined scoring
    SIMILARITY_WEIGHT = 0.5
    AUTHORITY_WEIGHT = 0.3
    FRESHNESS_WEIGHT = 0.2
    
    # Thresholds
    MIN_SIMILARITY_THRESHOLD = 0.3
    
    def __init__(
        self,
        vector_store: VectorStore | None = None,
        max_source_age_days: int | None = None,
        warn_source_age_days: int | None = None,
    ):
        """
        Initialize the Retrieval Layer.
        
        Args:
            vector_store: Optional VectorStore instance
            max_source_age_days: Maximum age for sources (None = no limit)
            warn_source_age_days: Age threshold for stale source warning
        """
        self.vector_store = vector_store or get_vector_store()
        self.max_source_age_days = max_source_age_days or settings.max_source_age_days
        self.warn_source_age_days = warn_source_age_days or settings.warn_source_age_days
    
    async def retrieve(
        self,
        analysis: QueryAnalysis,
        policy: PolicyDecision,
        user_roles: list[str],
        db: AsyncSession,
        max_results: int = 10,
    ) -> RetrievalResult:
        """
        Retrieve relevant sources for a query.
        
        Args:
            analysis: Query analysis from Query Analyzer
            policy: Policy decision with constraints
            user_roles: User's roles for access control
            db: Database session
            max_results: Maximum number of sources to return
            
        Returns:
            RetrievalResult with filtered, scored sources
        """
        logger.debug(
            "Starting retrieval",
            query_preview=analysis.query[:50],
            user_roles=user_roles,
        )
        
        warnings = []
        
        # Step 1: Vector search for initial candidates
        vector_results = self.vector_store.search(
            query=analysis.query,
            n_results=max_results * 3,  # Get more for filtering
        )
        
        if not vector_results:
            logger.info("No vector results found")
            return RetrievalResult(
                query=analysis.query,
                sources=[],
                total_found=0,
                total_used=0,
                best_similarity=0.0,
                average_authority=0.0,
                any_stale_sources=False,
                warnings=["No relevant documents found."],
            )
        
        # Step 2: Load full documents from database
        document_ids = [
            r["metadata"].get("document_id")
            for r in vector_results
            if r["metadata"].get("document_id")
        ]
        
        # Query documents from database
        stmt = select(Document).where(
            Document.id.in_([UUID(did) for did in document_ids if did]),
            Document.is_active == True,
        )
        result = await db.execute(stmt)
        documents = {str(doc.id): doc for doc in result.scalars().all()}
        
        # Step 3: Filter and score sources
        sources: list[RetrievedSource] = []
        now = datetime.now(timezone.utc)
        
        for vr in vector_results:
            doc_id = vr["metadata"].get("document_id")
            if not doc_id or doc_id not in documents:
                continue
            
            doc = documents[doc_id]
            
            # Access control check
            if not self._check_access(doc.access_roles, user_roles):
                logger.debug(
                    "Access denied to document",
                    document_id=doc_id,
                )
                continue
            
            # Source type check (if policy restricts)
            if policy.allowed_source_types:
                if doc.source_type not in policy.allowed_source_types:
                    logger.debug(
                        "Source type not allowed by policy",
                        document_id=doc_id,
                        source_type=doc.source_type,
                    )
                    continue
            
            # Calculate scores
            similarity_score = vr.get("similarity_score", 0.0)
            
            # Skip low similarity
            if similarity_score < self.MIN_SIMILARITY_THRESHOLD:
                continue
            
            authority_score = doc.authority_score
            freshness_score, is_stale, is_expired = self._calculate_freshness(
                doc.updated_at or doc.created_at,
                now,
                policy.max_source_age_days,
            )
            
            # Skip expired sources
            if is_expired:
                logger.debug(
                    "Source expired",
                    document_id=doc_id,
                    age_days=(now - (doc.updated_at or doc.created_at)).days,
                )
                continue
            
            # Calculate combined score
            combined_score = (
                self.SIMILARITY_WEIGHT * similarity_score +
                self.AUTHORITY_WEIGHT * authority_score +
                self.FRESHNESS_WEIGHT * freshness_score
            )
            
            source_warnings = []
            if is_stale:
                source_warnings.append(
                    f"Source is {(now - (doc.updated_at or doc.created_at)).days} days old."
                )
            
            sources.append(RetrievedSource(
                document_id=str(doc.id),
                title=doc.title,
                content=doc.content,
                source_type=doc.source_type,
                similarity_score=similarity_score,
                authority_score=authority_score,
                freshness_score=freshness_score,
                combined_score=combined_score,
                created_at=doc.created_at,
                updated_at=doc.updated_at,
                tags=doc.tags or [],
                metadata=doc.metadata or {},
                warnings=source_warnings,
            ))
        
        # Sort by combined score
        sources.sort(key=lambda s: s.combined_score, reverse=True)
        
        # Limit results
        sources = sources[:max_results]
        
        # Check minimum confidence requirement
        if sources and sources[0].combined_score < policy.min_confidence:
            warnings.append(
                f"Best source confidence ({sources[0].combined_score:.2f}) is below "
                f"required threshold ({policy.min_confidence:.2f})."
            )
        
        # Check if we have enough sources
        if len(sources) < policy.required_sources:
            warnings.append(
                f"Found {len(sources)} sources but {policy.required_sources} required."
            )
        
        any_stale = any(s.warnings for s in sources)
        if any_stale:
            warnings.append("Some sources may be outdated.")
        
        result = RetrievalResult(
            query=analysis.query,
            sources=sources,
            total_found=len(vector_results),
            total_used=len(sources),
            best_similarity=sources[0].similarity_score if sources else 0.0,
            average_authority=sum(s.authority_score for s in sources) / len(sources) if sources else 0.0,
            any_stale_sources=any_stale,
            warnings=warnings,
        )
        
        logger.info(
            "Retrieval completed",
            total_found=result.total_found,
            total_used=result.total_used,
            best_similarity=result.best_similarity,
            warnings_count=len(warnings),
        )
        
        return result
    
    def _check_access(
        self,
        document_roles: list[str],
        user_roles: list[str],
    ) -> bool:
        """
        Check if user has access to document.
        
        Args:
            document_roles: Roles allowed to access the document
            user_roles: User's roles
            
        Returns:
            True if access is allowed
        """
        # Empty document_roles means public access
        if not document_roles:
            return True
        
        # Admin always has access
        if "admin" in user_roles:
            return True
        
        # Check for role intersection
        return bool(set(document_roles) & set(user_roles))
    
    def _calculate_freshness(
        self,
        doc_date: datetime,
        now: datetime,
        max_age_days: int | None,
    ) -> tuple[float, bool, bool]:
        """
        Calculate freshness score for a document.
        
        Args:
            doc_date: Document date (updated_at or created_at)
            now: Current time
            max_age_days: Maximum allowed age (from policy)
            
        Returns:
            Tuple of (freshness_score, is_stale, is_expired)
        """
        if doc_date.tzinfo is None:
            doc_date = doc_date.replace(tzinfo=timezone.utc)
        
        age_days = (now - doc_date).days
        
        # Check if expired
        effective_max = max_age_days or self.max_source_age_days
        is_expired = age_days > effective_max
        
        # Check if stale
        is_stale = age_days > self.warn_source_age_days
        
        # Calculate score (linear decay)
        if age_days <= 0:
            score = 1.0
        elif age_days >= effective_max:
            score = 0.0
        else:
            score = 1.0 - (age_days / effective_max)
        
        return score, is_stale, is_expired
