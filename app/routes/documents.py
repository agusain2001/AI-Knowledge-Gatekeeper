"""
AI Knowledge Gatekeeper - Document Routes

Document management endpoints.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import TokenData, Permission, require_permission
from app.components.vector_store import get_vector_store
from app.logging_config import get_logger
from app.models.database import get_db
from app.models.models import Document
from app.schemas.requests import DocumentCreateRequest, DocumentUpdateRequest
from app.schemas.responses import DocumentResponse, DocumentListResponse

logger = get_logger("routes.documents")

router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new document",
    description="Add a new document to the knowledge base. The document will be indexed for vector search."
)
async def create_document(
    request: DocumentCreateRequest,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_DOCUMENTS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentResponse:
    """Create a new document in the knowledge base."""
    
    logger.info(
        "Creating document",
        title=request.title,
        source_type=request.source_type,
        user_id=user.user_id,
    )
    
    # Create document in database
    document = Document(
        title=request.title,
        content=request.content,
        source_type=request.source_type,
        authority_score=request.authority_score,
        access_roles=request.access_roles,
        tags=request.tags,
        metadata=request.metadata,
    )
    
    db.add(document)
    await db.flush()
    
    # Index in vector store
    try:
        vector_store = get_vector_store()
        embedding_id = vector_store.add_document(
            document_id=str(document.id),
            content=request.content,
            metadata={
                "title": request.title,
                "source_type": request.source_type,
                "authority_score": request.authority_score,
                "tags": request.tags,
            }
        )
        
        document.embedding_id = embedding_id
        await db.flush()
        
    except Exception as e:
        logger.error(
            "Failed to index document in vector store",
            document_id=str(document.id),
            error=str(e),
        )
        # Continue even if indexing fails - document is still in database
    
    await db.refresh(document)
    
    logger.info(
        "Document created",
        document_id=str(document.id),
    )
    
    return DocumentResponse.model_validate(document)


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List documents",
    description="List all documents in the knowledge base with pagination."
)
async def list_documents(
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_DOCUMENTS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    source_type: str | None = Query(None, description="Filter by source type"),
    limit: int = Query(50, ge=1, le=500, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Result offset"),
) -> DocumentListResponse:
    """List documents with optional filtering."""
    
    # Build query
    query = select(Document).where(Document.is_active == True)
    
    if source_type:
        query = query.where(Document.source_type == source_type)
    
    # Get total count
    count_query = select(func.count()).select_from(
        query.subquery()
    )
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0
    
    # Get paginated results
    query = query.order_by(Document.created_at.desc())
    query = query.limit(limit).offset(offset)
    
    result = await db.execute(query)
    documents = result.scalars().all()
    
    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(d) for d in documents],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get a document",
    description="Get a specific document by ID."
)
async def get_document(
    document_id: UUID,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_DOCUMENTS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentResponse:
    """Get a document by ID."""
    
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.is_active == True,
        )
    )
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )
    
    return DocumentResponse.model_validate(document)


@router.patch(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Update a document",
    description="Update an existing document. Only provided fields will be updated."
)
async def update_document(
    document_id: UUID,
    request: DocumentUpdateRequest,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_DOCUMENTS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentResponse:
    """Update a document."""
    
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.is_active == True,
        )
    )
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )
    
    # Update fields
    update_data = request.model_dump(exclude_unset=True)
    content_updated = False
    
    for field, value in update_data.items():
        if value is not None:
            setattr(document, field, value)
            if field == "content":
                content_updated = True
    
    # Re-index if content changed
    if content_updated:
        try:
            vector_store = get_vector_store()
            vector_store.update_document(
                document_id=str(document.id),
                content=document.content,
                metadata={
                    "title": document.title,
                    "source_type": document.source_type,
                    "authority_score": document.authority_score,
                    "tags": document.tags,
                }
            )
        except Exception as e:
            logger.error(
                "Failed to update document in vector store",
                document_id=str(document.id),
                error=str(e),
            )
    
    await db.flush()
    await db.refresh(document)
    
    logger.info(
        "Document updated",
        document_id=str(document.id),
    )
    
    return DocumentResponse.model_validate(document)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document",
    description="Soft delete a document from the knowledge base."
)
async def delete_document(
    document_id: UUID,
    user: Annotated[TokenData, Depends(require_permission(Permission.MANAGE_DOCUMENTS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a document (soft delete)."""
    
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.is_active == True,
        )
    )
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found"
        )
    
    # Soft delete
    document.is_active = False
    
    # Remove from vector store
    try:
        vector_store = get_vector_store()
        vector_store.delete_document(str(document.id))
    except Exception as e:
        logger.error(
            "Failed to delete document from vector store",
            document_id=str(document.id),
            error=str(e),
        )
    
    await db.flush()
    
    logger.info(
        "Document deleted",
        document_id=str(document.id),
    )
