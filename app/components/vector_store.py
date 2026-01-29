"""
AI Knowledge Gatekeeper - Vector Store

ChromaDB integration for vector similarity search.
Falls back to in-memory storage if ChromaDB is not available.
"""

import uuid
from datetime import datetime, timezone
from typing import Any

try:
    import chromadb
    from chromadb.config import Settings as ChromaSettings
    CHROMADB_AVAILABLE = True
except ImportError:
    CHROMADB_AVAILABLE = False
    chromadb = None

from app.config import settings
from app.logging_config import get_logger

logger = get_logger("vector_store")


class VectorStore:
    """
    Vector store using ChromaDB.
    
    Handles embedding storage and similarity search
    for the knowledge base documents.
    
    Falls back to in-memory storage if ChromaDB is not available.
    """
    
    def __init__(
        self,
        persist_directory: str | None = None,
        collection_name: str | None = None,
    ):
        """
        Initialize the vector store.
        
        Args:
            persist_directory: Directory for persistent storage
            collection_name: Name of the ChromaDB collection
        """
        self.persist_directory = persist_directory or settings.chroma_persist_directory
        self.collection_name = collection_name or settings.chroma_collection_name
        
        # In-memory fallback storage
        self._memory_store: dict[str, dict[str, Any]] = {}
        self._client = None
        self._collection = None
        
        if CHROMADB_AVAILABLE:
            try:
                # Initialize ChromaDB client
                self._client = chromadb.PersistentClient(
                    path=self.persist_directory,
                    settings=ChromaSettings(
                        anonymized_telemetry=False,
                        allow_reset=True,
                    )
                )
                
                # Get or create collection
                self._collection = self._client.get_or_create_collection(
                    name=self.collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
                
                logger.info(
                    "Vector store initialized with ChromaDB",
                    persist_directory=self.persist_directory,
                    collection_name=self.collection_name,
                    document_count=self._collection.count(),
                )
            except Exception as e:
                logger.warning(
                    "Failed to initialize ChromaDB, using in-memory fallback",
                    error=str(e),
                )
                self._client = None
                self._collection = None
        else:
            logger.warning(
                "ChromaDB not available, using in-memory fallback storage",
            )
    
    def _use_chromadb(self) -> bool:
        """Check if ChromaDB is available and initialized."""
        return self._collection is not None
    
    def add_document(
        self,
        document_id: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """
        Add a document to the vector store.
        
        Args:
            document_id: Unique document identifier
            content: Document text content
            metadata: Optional metadata to store
            
        Returns:
            The embedding ID
        """
        embedding_id = f"emb_{document_id}"
        
        # Prepare metadata
        safe_metadata = self._prepare_metadata(metadata or {})
        safe_metadata["document_id"] = document_id
        safe_metadata["indexed_at"] = datetime.now(timezone.utc).isoformat()
        
        if self._use_chromadb():
            self._collection.add(
                ids=[embedding_id],
                documents=[content],
                metadatas=[safe_metadata],
            )
        else:
            # In-memory fallback
            self._memory_store[embedding_id] = {
                "content": content,
                "metadata": safe_metadata,
            }
        
        logger.debug(
            "Document added to vector store",
            document_id=document_id,
            embedding_id=embedding_id,
        )
        
        return embedding_id
    
    def update_document(
        self,
        document_id: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """
        Update an existing document in the vector store.
        
        Args:
            document_id: Document identifier
            content: New document content
            metadata: New metadata
            
        Returns:
            The embedding ID
        """
        embedding_id = f"emb_{document_id}"
        
        safe_metadata = self._prepare_metadata(metadata or {})
        safe_metadata["document_id"] = document_id
        safe_metadata["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        if self._use_chromadb():
            self._collection.update(
                ids=[embedding_id],
                documents=[content],
                metadatas=[safe_metadata],
            )
        else:
            # In-memory fallback
            self._memory_store[embedding_id] = {
                "content": content,
                "metadata": safe_metadata,
            }
        
        logger.debug(
            "Document updated in vector store",
            document_id=document_id,
        )
        
        return embedding_id
    
    def delete_document(self, document_id: str) -> bool:
        """
        Delete a document from the vector store.
        
        Args:
            document_id: Document identifier
            
        Returns:
            True if deleted
        """
        embedding_id = f"emb_{document_id}"
        
        try:
            if self._use_chromadb():
                self._collection.delete(ids=[embedding_id])
            else:
                if embedding_id in self._memory_store:
                    del self._memory_store[embedding_id]
            
            logger.debug("Document deleted from vector store", document_id=document_id)
            return True
        except Exception as e:
            logger.warning(
                "Failed to delete document from vector store",
                document_id=document_id,
                error=str(e),
            )
            return False
    
    def search(
        self,
        query: str,
        n_results: int = 10,
        where: dict[str, Any] | None = None,
        where_document: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Search for similar documents.
        
        Args:
            query: Search query text
            n_results: Maximum number of results
            where: Metadata filter conditions
            where_document: Document content filter conditions
            
        Returns:
            List of matching documents with scores
        """
        if self._use_chromadb():
            results = self._collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where,
                where_document=where_document,
                include=["documents", "metadatas", "distances"],
            )
            
            # Transform results into a more usable format
            documents = []
            
            if results and results["ids"] and results["ids"][0]:
                for i, doc_id in enumerate(results["ids"][0]):
                    doc = {
                        "embedding_id": doc_id,
                        "content": results["documents"][0][i] if results["documents"] else "",
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "distance": results["distances"][0][i] if results["distances"] else 0.0,
                        "similarity_score": 1 - (results["distances"][0][i] if results["distances"] else 0.0),
                    }
                    documents.append(doc)
        else:
            # Simple in-memory search (keyword matching)
            query_lower = query.lower()
            documents = []
            
            for emb_id, data in self._memory_store.items():
                content = data["content"].lower()
                # Simple keyword matching score
                words = query_lower.split()
                matches = sum(1 for word in words if word in content)
                if matches > 0:
                    score = matches / len(words)
                    documents.append({
                        "embedding_id": emb_id,
                        "content": data["content"],
                        "metadata": data["metadata"],
                        "distance": 1 - score,
                        "similarity_score": score,
                    })
            
            # Sort by score and limit
            documents = sorted(documents, key=lambda x: x["similarity_score"], reverse=True)[:n_results]
        
        logger.debug(
            "Vector search completed",
            query_preview=query[:50],
            results_count=len(documents),
        )
        
        return documents
    
    def get_document(self, document_id: str) -> dict[str, Any] | None:
        """
        Get a specific document by ID.
        
        Args:
            document_id: Document identifier
            
        Returns:
            Document data or None if not found
        """
        embedding_id = f"emb_{document_id}"
        
        try:
            if self._use_chromadb():
                results = self._collection.get(
                    ids=[embedding_id],
                    include=["documents", "metadatas"],
                )
                
                if results and results["ids"]:
                    return {
                        "embedding_id": embedding_id,
                        "content": results["documents"][0] if results["documents"] else "",
                        "metadata": results["metadatas"][0] if results["metadatas"] else {},
                    }
            else:
                if embedding_id in self._memory_store:
                    data = self._memory_store[embedding_id]
                    return {
                        "embedding_id": embedding_id,
                        "content": data["content"],
                        "metadata": data["metadata"],
                    }
        except Exception:
            pass
        
        return None
    
    def count(self) -> int:
        """Get the total number of documents in the store."""
        if self._use_chromadb():
            return self._collection.count()
        return len(self._memory_store)
    
    def reset(self) -> None:
        """
        Delete all documents from the collection.
        
        WARNING: This is destructive and cannot be undone.
        """
        if self._use_chromadb():
            self._client.delete_collection(self.collection_name)
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        else:
            self._memory_store.clear()
        
        logger.warning("Vector store reset - all documents deleted")
    
    def _prepare_metadata(self, metadata: dict[str, Any]) -> dict[str, Any]:
        """
        Prepare metadata for storage.
        
        ChromaDB only supports simple types (str, int, float, bool).
        Complex types are converted to strings.
        """
        safe = {}
        
        for key, value in metadata.items():
            if isinstance(value, (str, int, float, bool)):
                safe[key] = value
            elif isinstance(value, datetime):
                safe[key] = value.isoformat()
            elif isinstance(value, list):
                safe[key] = ",".join(str(v) for v in value)
            elif value is None:
                continue
            else:
                safe[key] = str(value)
        
        return safe


# Singleton instance
_vector_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """Get or create the vector store singleton."""
    global _vector_store
    
    if _vector_store is None:
        _vector_store = VectorStore()
    
    return _vector_store
