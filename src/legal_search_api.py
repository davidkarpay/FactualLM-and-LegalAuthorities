#!/usr/bin/env python3
"""
Production REST API for Legal Search System

Provides high-performance REST endpoints for:
- Hybrid legal document search (vector + keyword + graph)
- RAG context generation for LLM integration
- Legal reasoning chain generation
- Fine-tuning dataset export
- Legal knowledge graph exploration

Built with FastAPI for production deployment and scalability.
"""

import asyncio
import hashlib
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Union
import json
import logging

from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel, Field
import uvicorn

# Import our legal AI components
from hybrid_legal_search import HybridLegalSearchEngine, HybridSearchResult
from legal_rag_interface import LegalRAGInterface
from unified_legal_rag import UnifiedLegalRAG
from legal_knowledge_graph import LegalKnowledgeGraph

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# FastAPI app
app = FastAPI(
    title="Florida Legal AI Search API",
    description="Production API for hybrid legal document search and LLM integration",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware for web client access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global system instances (initialized on startup)
search_engine: Optional[HybridLegalSearchEngine] = None
rag_interface: Optional[LegalRAGInterface] = None
knowledge_graph: Optional[LegalKnowledgeGraph] = None

# Request/Response Models
class SearchRequest(BaseModel):
    query: str = Field(..., description="Legal search query", min_length=1, max_length=500)
    max_results: int = Field(10, description="Maximum number of results", ge=1, le=50)
    search_types: Optional[List[str]] = Field(None, description="Search types: vector, keyword, graph")
    boost_authority: bool = Field(True, description="Apply legal authority weighting")
    explain: bool = Field(False, description="Include search explanation")

class SearchResponse(BaseModel):
    query: str
    results: List[Dict[str, Any]]
    total_results: int
    search_time_ms: float
    search_methods: List[str]
    explanation: Optional[Dict[str, Any]] = None

class RAGRequest(BaseModel):
    query: str = Field(..., description="Legal question for RAG context", min_length=1)
    max_context_docs: int = Field(5, description="Maximum context documents", ge=1, le=10)
    query_type: str = Field("general", description="Query type for specialized templates")
    include_reasoning_chain: bool = Field(True, description="Include legal reasoning structure")

class RAGResponse(BaseModel):
    query: str
    context_documents: List[Dict[str, Any]]
    legal_framework: List[str]
    meta_instructions: str
    reasoning_chain: Optional[Dict[str, Any]] = None
    query_classification: str
    confidence: float

class KnowledgeGraphRequest(BaseModel):
    doc_id: str = Field(..., description="Document ID to explore")
    max_related: int = Field(10, description="Maximum related documents", ge=1, le=20)
    min_strength: float = Field(0.3, description="Minimum relationship strength", ge=0.0, le=1.0)

class HealthResponse(BaseModel):
    status: str
    timestamp: str
    system_info: Dict[str, Any]

# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize legal AI system components on startup."""
    global search_engine, rag_interface, knowledge_graph
    
    logger.info("🚀 Starting Florida Legal AI Search API...")
    
    try:
        # Initialize components with error handling
        data_dir = Path("data")
        
        logger.info("Loading search engine...")
        search_engine = HybridLegalSearchEngine(data_dir)
        
        logger.info("Loading RAG interface...")  
        rag_interface = LegalRAGInterface(data_dir)
        
        # Note: Knowledge graph is very resource intensive, so we'll initialize it lazily
        logger.info("Knowledge graph will be initialized on first use")
        knowledge_graph = None  # Initialize lazily
        
        logger.info("✅ Legal AI system core components initialized successfully")
        
    except Exception as e:
        logger.error(f"❌ Failed to initialize legal AI system: {e}")
        # Don't raise - allow API to start with degraded functionality
        logger.info("API will start with limited functionality")

# Health check endpoint
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """System health check and status information."""
    
    if not search_engine or not rag_interface:
        raise HTTPException(status_code=503, detail="System not fully initialized")
    
    # Get system statistics
    system_info = {
        "total_documents": sum(len(docs) for docs in search_engine.rag_system.documents.values()),
        "document_types": list(search_engine.rag_system.documents.keys()),
        "knowledge_graph_relationships": len(knowledge_graph.relationships) if knowledge_graph else 0,
        "faiss_indices": list(search_engine.rag_system.indices.keys()),
        "vector_search_available": search_engine._has_vector_capability(),
        "api_version": "1.0.0"
    }
    
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        system_info=system_info
    )

# Search endpoints
@app.post("/search", response_model=SearchResponse)
async def hybrid_search(request: SearchRequest):
    """Perform hybrid legal document search with multiple methodologies."""
    
    if not search_engine:
        raise HTTPException(status_code=503, detail="Search engine not initialized")
    
    start_time = time.time()
    
    try:
        # Perform search
        results = search_engine.search(
            query=request.query,
            max_results=request.max_results,
            search_types=request.search_types,
            boost_authority=request.boost_authority
        )
        
        search_time_ms = (time.time() - start_time) * 1000
        
        # Convert results to dictionaries
        result_dicts = []
        for result in results:
            result_dict = {
                "doc_id": result.doc_id,
                "doc_type": result.doc_type,
                "title": result.title,
                "content": result.content[:1000],  # Truncate for API response
                "total_score": result.total_score,
                "vector_score": result.vector_score,
                "keyword_score": result.keyword_score,
                "graph_score": result.graph_score,
                "precedence_score": result.precedence_score,
                "legal_authority_level": result.legal_authority_level,
                "match_reasons": result.match_reasons or []
            }
            result_dicts.append(result_dict)
        
        # Get search explanation if requested
        explanation = None
        if request.explain:
            explanation = search_engine.explain_search(request.query, request.max_results)
        
        # Determine which search methods were used
        search_methods = request.search_types or (
            ['vector', 'keyword', 'graph'] if search_engine._has_vector_capability() 
            else ['keyword', 'graph']
        )
        
        return SearchResponse(
            query=request.query,
            results=result_dicts,
            total_results=len(results),
            search_time_ms=search_time_ms,
            search_methods=search_methods,
            explanation=explanation
        )
        
    except Exception as e:
        logger.error(f"Search error: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

@app.get("/search")
async def simple_search(
    q: str = Query(..., description="Search query"),
    limit: int = Query(10, description="Max results", ge=1, le=50)
):
    """Simple GET endpoint for basic search queries."""
    
    request = SearchRequest(query=q, max_results=limit)
    return await hybrid_search(request)

# RAG endpoints
@app.post("/rag/context", response_model=RAGResponse)
async def get_rag_context(request: RAGRequest):
    """Generate RAG context for LLM integration."""
    
    if not rag_interface:
        raise HTTPException(status_code=503, detail="RAG interface not initialized")
    
    try:
        # Generate RAG prompt
        rag_prompt = rag_interface.generate_rag_prompt(
            user_query=request.query,
            query_type=request.query_type,
            max_context_docs=request.max_context_docs
        )
        
        # Generate reasoning chain if requested
        reasoning_chain = None
        if request.include_reasoning_chain:
            reasoning = rag_interface.generate_legal_reasoning_chain(request.query)
            reasoning_chain = {
                "legal_framework": reasoning.legal_framework,
                "reasoning_steps": reasoning.reasoning_steps,
                "confidence": reasoning.confidence,
                "sources": reasoning.sources
            }
        
        return RAGResponse(
            query=request.query,
            context_documents=rag_prompt.context_documents,
            legal_framework=rag_prompt.legal_framework,
            meta_instructions=rag_prompt.meta_instructions,
            reasoning_chain=reasoning_chain,
            query_classification=rag_interface._classify_query_type(request.query),
            confidence=reasoning_chain["confidence"] if reasoning_chain else 0.5
        )
        
    except Exception as e:
        logger.error(f"RAG context error: {e}")
        raise HTTPException(status_code=500, detail=f"RAG context generation failed: {str(e)}")

@app.get("/rag/meta-prompts")
async def get_meta_prompts():
    """Get available meta-prompting templates for legal reasoning."""
    
    if not rag_interface:
        raise HTTPException(status_code=503, detail="RAG interface not initialized")
    
    return rag_interface.create_meta_prompt_suite()

# Knowledge graph endpoints
def _ensure_knowledge_graph():
    """Lazy initialization of knowledge graph."""
    global knowledge_graph
    if not knowledge_graph:
        logger.info("Initializing knowledge graph...")
        knowledge_graph = LegalKnowledgeGraph(Path("data"))
        logger.info("✅ Knowledge graph initialized")
    return knowledge_graph

@app.post("/graph/related")
async def get_related_documents(request: KnowledgeGraphRequest):
    """Find documents related to a given document via knowledge graph."""
    
    kg = _ensure_knowledge_graph()
    if not kg:
        raise HTTPException(status_code=503, detail="Knowledge graph not initialized")
    
    try:
        related_docs = kg.get_related_documents(
            doc_id=request.doc_id,
            max_results=request.max_related,
            min_strength=request.min_strength
        )
        
        # Format response
        related_list = []
        for doc_id, strength, rel_type in related_docs:
            related_list.append({
                "doc_id": doc_id,
                "relationship_strength": strength,
                "relationship_type": rel_type
            })
        
        return {
            "source_document": request.doc_id,
            "related_documents": related_list,
            "total_found": len(related_list)
        }
        
    except Exception as e:
        logger.error(f"Knowledge graph error: {e}")
        raise HTTPException(status_code=500, detail=f"Knowledge graph query failed: {str(e)}")

@app.get("/graph/concepts/{concept_name}")
async def get_concept_network(concept_name: str):
    """Get legal concept network and relationships."""
    
    kg = _ensure_knowledge_graph()
    if not kg:
        raise HTTPException(status_code=503, detail="Knowledge graph not initialized")
    
    try:
        network = kg.get_concept_network(concept_name)
        return network
        
    except Exception as e:
        logger.error(f"Concept network error: {e}")
        raise HTTPException(status_code=500, detail=f"Concept network query failed: {str(e)}")

# Fine-tuning and training endpoints
@app.post("/training/export")
async def export_fine_tuning_data(
    background_tasks: BackgroundTasks,
    queries: List[str] = None,
    format: str = Query("jsonl", description="Export format"),
    filename: str = Query("legal_training_data", description="Output filename")
):
    """Export fine-tuning dataset for legal LLM training."""
    
    if not rag_interface:
        raise HTTPException(status_code=503, detail="RAG interface not initialized")
    
    # Default queries if none provided
    if not queries:
        queries = [
            "What are the requirements for a valid search warrant?",
            "When must Miranda warnings be given?",
            "How should reasonable doubt be explained to a jury?",
            "What are the time limits for pretrial motions?",
            "When can evidence be suppressed under the exclusionary rule?"
        ]
    
    try:
        # Generate training data
        output_file = Path(f"data/{filename}.{format}")
        training_data = rag_interface.export_fine_tuning_dataset(output_file, queries)
        
        return {
            "status": "success",
            "filename": str(output_file),
            "training_examples": len(training_data),
            "queries_processed": len(queries),
            "format": format
        }
        
    except Exception as e:
        logger.error(f"Training data export error: {e}")
        raise HTTPException(status_code=500, detail=f"Training data export failed: {str(e)}")

@app.get("/training/download/{filename}")
async def download_training_file(filename: str):
    """Download exported training data file."""
    
    file_path = Path(f"data/{filename}")
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(file_path, filename=filename)

# Statistics and analytics endpoints
@app.get("/stats")
async def get_system_statistics():
    """Get comprehensive system statistics and capabilities."""
    
    if not search_engine or not rag_interface:
        raise HTTPException(status_code=503, detail="System not fully initialized")
    
    # Collect statistics from all components
    rag_status = search_engine.rag_system.get_system_status()
    capabilities = rag_interface.get_system_capabilities()
    
    # Get knowledge graph stats if available
    kg_stats = {}
    if knowledge_graph:
        kg_stats = {
            "total_relationships": len(knowledge_graph.relationships),
            "total_concepts": len(knowledge_graph.concepts),
            "relationship_types": list(set(rel.relationship_type for rel in knowledge_graph.relationships))
        }
    else:
        kg_stats = {
            "total_relationships": 0,
            "total_concepts": 0,
            "relationship_types": [],
            "note": "Knowledge graph not initialized (lazy loading)"
        }
    
    stats = {
        "document_statistics": rag_status,
        "ai_capabilities": capabilities,
        "knowledge_graph_stats": kg_stats,
        "api_stats": {
            "total_endpoints": len(app.routes),
            "version": "1.0.0",
            "deployment_ready": True
        }
    }
    
    return stats

# Error handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return {"error": "Endpoint not found", "detail": str(exc)}

@app.exception_handler(500)
async def internal_error_handler(request, exc):
    return {"error": "Internal server error", "detail": str(exc)}

# Production server configuration
def create_app():
    """Factory function for creating the FastAPI app."""
    return app

if __name__ == "__main__":
    # Development server
    uvicorn.run(
        "legal_search_api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        workers=1,
        log_level="info"
    )