"""
FastAPI REST API for Florida Statutes search.

Provides high-performance search endpoints with <150ms response time for k=10 searches.
"""

import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Path as FastAPIPath
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from build_index import IndexLoader
from schema import SearchResult, SearchResponse

# Global variables for the loaded index
_index_loader: Optional[IndexLoader] = None
_index_loaded_at: Optional[datetime] = None


# Request/Response models
class SearchRequest(BaseModel):
    """Search request model."""
    query: str
    k: int = 10
    title_filter: Optional[str] = None
    chapter_filter: Optional[int] = None
    min_score: float = 0.0


class SectionResponse(BaseModel):
    """Section detail response."""
    id: str
    citation: str
    title_roman: str
    title_name: str
    chapter_num: int
    chapter_name: str
    section_code: str
    section_name: str
    label_path: str
    text: str
    source_url: str
    retrieved_at: str
    edition_year: int


class StatsResponse(BaseModel):
    """API statistics response."""
    total_documents: int
    index_loaded_at: Optional[datetime]
    model_name: str
    embedding_dimension: int
    api_version: str = "1.0"


# FastAPI app
app = FastAPI(
    title="Florida Statutes Search API",
    description="Semantic search API for 2024 Florida Statutes with FAISS indexing",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def load_index(index_dir: Path = Path("data/faiss")):
    """Load the search index if not already loaded."""
    global _index_loader, _index_loaded_at
    
    if _index_loader is None:
        _index_loader = IndexLoader(index_dir)
        _index_loader.load()
        _index_loaded_at = datetime.utcnow()
    
    return _index_loader


def apply_filters(
    results: List[tuple], 
    title_filter: Optional[str],
    chapter_filter: Optional[int],
    min_score: float
) -> List[tuple]:
    """Apply filters to search results."""
    
    filtered_results = []
    
    for score, doc in results:
        # Score filter
        if score < min_score:
            continue
        
        # Title filter
        if title_filter and doc.get('title_roman', '').upper() != title_filter.upper():
            continue
        
        # Chapter filter
        if chapter_filter is not None and doc.get('chapter_num') != chapter_filter:
            continue
        
        filtered_results.append((score, doc))
    
    return filtered_results


def create_search_result(score: float, doc: Dict[str, Any]) -> SearchResult:
    """Create a SearchResult from score and document."""
    
    # Generate snippet (first 150 chars with ellipsis)
    text = doc.get('text', '')
    snippet = text[:150] + "..." if len(text) > 150 else text
    
    return SearchResult(
        id=doc['id'],
        score=score,
        citation=doc['citation'],
        title=doc.get('section_name', ''),
        label_path=doc['label_path'],
        text=text,
        snippet=snippet,
        source_url=doc['source_url'],
        metadata={
            'title_roman': doc.get('title_roman'),
            'title_name': doc.get('title_name'),
            'chapter_num': doc.get('chapter_num'),
            'chapter_name': doc.get('chapter_name'),
            'section_code': doc.get('section_code'),
            'retrieved_at': doc.get('retrieved_at'),
            'edition_year': doc.get('edition_year')
        }
    )


@app.on_event("startup")
async def startup_event():
    """Initialize the search index on startup."""
    try:
        load_index()
        print(f"✓ Search index loaded with {len(_index_loader.documents)} documents")
    except Exception as e:
        print(f"✗ Failed to load search index: {e}")
        print("API will not be functional until index is available")


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Florida Statutes Search API",
        "version": "1.0.0",
        "description": "Semantic search API for 2024 Florida Statutes",
        "endpoints": {
            "search": "/search",
            "section": "/section/{id}",
            "stats": "/stats",
            "health": "/health"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    
    try:
        loader = load_index()
        return {
            "status": "healthy",
            "index_loaded": _index_loaded_at is not None,
            "documents_count": len(loader.documents) if loader else 0,
            "timestamp": datetime.utcnow()
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.utcnow()
            }
        )


@app.get("/search", response_model=SearchResponse)
async def search_statutes(
    q: str = Query(..., description="Search query", min_length=1),
    k: int = Query(10, description="Number of results", ge=1, le=100),
    title: Optional[str] = Query(None, description="Filter by title (e.g., 'IX')"),
    chapter: Optional[int] = Query(None, description="Filter by chapter number"),
    min_score: float = Query(0.0, description="Minimum similarity score", ge=0.0, le=1.0),
    format: str = Query("json", description="Response format")
):
    """Search Florida Statutes for relevant sections."""
    
    start_time = time.time()
    
    try:
        # Load index if needed
        loader = load_index()
        
        # Perform search (get extra results for filtering)
        search_k = min(k * 3, 100) if (title or chapter or min_score > 0) else k
        raw_results = loader.search(q, k=search_k)
        
        # Apply filters
        filtered_results = apply_filters(raw_results, title, chapter, min_score)
        
        # Limit to requested number of results
        final_results = filtered_results[:k]
        
        # Convert to SearchResult objects
        search_results = [
            create_search_result(score, doc) 
            for score, doc in final_results
        ]
        
        # Calculate response time
        total_time_ms = (time.time() - start_time) * 1000
        
        # Build filters applied dict
        filters_applied = {}
        if title:
            filters_applied['title'] = title
        if chapter:
            filters_applied['chapter'] = str(chapter)
        if min_score > 0:
            filters_applied['min_score'] = str(min_score)
        
        return SearchResponse(
            query=q,
            k=k,
            results=search_results,
            total_time_ms=total_time_ms,
            filters_applied=filters_applied
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@app.post("/search", response_model=SearchResponse)
async def search_statutes_post(request: SearchRequest):
    """Search Florida Statutes (POST version for complex queries)."""
    
    start_time = time.time()
    
    try:
        # Load index if needed
        loader = load_index()
        
        # Perform search
        search_k = min(request.k * 3, 100) if (
            request.title_filter or request.chapter_filter or request.min_score > 0
        ) else request.k
        
        raw_results = loader.search(request.query, k=search_k)
        
        # Apply filters
        filtered_results = apply_filters(
            raw_results, 
            request.title_filter, 
            request.chapter_filter, 
            request.min_score
        )
        
        # Limit results
        final_results = filtered_results[:request.k]
        
        # Convert to SearchResult objects
        search_results = [
            create_search_result(score, doc) 
            for score, doc in final_results
        ]
        
        # Calculate response time
        total_time_ms = (time.time() - start_time) * 1000
        
        # Build filters applied dict
        filters_applied = {}
        if request.title_filter:
            filters_applied['title'] = request.title_filter
        if request.chapter_filter:
            filters_applied['chapter'] = str(request.chapter_filter)
        if request.min_score > 0:
            filters_applied['min_score'] = str(request.min_score)
        
        return SearchResponse(
            query=request.query,
            k=request.k,
            results=search_results,
            total_time_ms=total_time_ms,
            filters_applied=filters_applied
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@app.get("/section/{section_id}", response_model=SectionResponse)
async def get_section(
    section_id: str = FastAPIPath(..., description="Section ID (e.g., 'IX_97_97.012_(1)')")
):
    """Get details for a specific section by ID."""
    
    try:
        # Load index if needed
        loader = load_index()
        
        # Find the document
        doc = None
        for document in loader.documents:
            if document['id'] == section_id:
                doc = document
                break
        
        if not doc:
            raise HTTPException(status_code=404, detail=f"Section '{section_id}' not found")
        
        return SectionResponse(
            id=doc['id'],
            citation=doc['citation'],
            title_roman=doc['title_roman'],
            title_name=doc['title_name'],
            chapter_num=doc['chapter_num'],
            chapter_name=doc['chapter_name'],
            section_code=doc['section_code'],
            section_name=doc['section_name'],
            label_path=doc['label_path'],
            text=doc['text'],
            source_url=doc['source_url'],
            retrieved_at=doc['retrieved_at'],
            edition_year=doc['edition_year']
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Section lookup failed: {str(e)}")


@app.get("/section/{section_id}/related")
async def get_related_sections(
    section_id: str = FastAPIPath(..., description="Section ID"),
    k: int = Query(5, description="Number of related sections", ge=1, le=20)
):
    """Get sections related to the specified section."""
    
    try:
        # Load index if needed
        loader = load_index()
        
        # Find the target document
        target_doc = None
        for document in loader.documents:
            if document['id'] == section_id:
                target_doc = document
                break
        
        if not target_doc:
            raise HTTPException(status_code=404, detail=f"Section '{section_id}' not found")
        
        # Search for related content using the section text
        search_text = target_doc['text'][:500]  # Use first 500 chars
        results = loader.search(search_text, k=k+3)  # Get extra to filter out self
        
        # Filter out the target section itself
        related_results = [
            (score, doc) for score, doc in results
            if doc['id'] != section_id
        ][:k]
        
        # Convert to search results
        related_sections = [
            create_search_result(score, doc) 
            for score, doc in related_results
        ]
        
        return {
            "section_id": section_id,
            "related_sections": related_sections,
            "count": len(related_sections)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Related sections lookup failed: {str(e)}")


@app.get("/stats", response_model=StatsResponse)
async def get_stats():
    """Get API and index statistics."""
    
    try:
        loader = load_index()
        
        return StatsResponse(
            total_documents=len(loader.documents),
            index_loaded_at=_index_loaded_at,
            model_name=loader.metadata.model_name if loader.metadata else "unknown",
            embedding_dimension=loader.metadata.dimension if loader.metadata else 0
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Stats retrieval failed: {str(e)}")


@app.get("/titles")
async def get_titles():
    """Get list of available titles."""
    
    try:
        loader = load_index()
        
        titles = {}
        for doc in loader.documents:
            title_roman = doc.get('title_roman')
            title_name = doc.get('title_name')
            if title_roman and title_name:
                if title_roman not in titles:
                    titles[title_roman] = {
                        'name': title_name,
                        'chapters': set()
                    }
                chapter_num = doc.get('chapter_num')
                if chapter_num:
                    titles[title_roman]['chapters'].add(chapter_num)
        
        # Convert sets to sorted lists
        for title_info in titles.values():
            title_info['chapters'] = sorted(list(title_info['chapters']))
        
        return {
            'titles': titles,
            'count': len(titles)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Titles retrieval failed: {str(e)}")


@app.get("/suggest")
async def suggest_queries(
    q: str = Query(..., description="Partial query for suggestions", min_length=1),
    limit: int = Query(5, description="Maximum number of suggestions", ge=1, le=10)
):
    """Get query suggestions based on partial input."""
    
    # Simple suggestion logic based on common legal terms
    legal_terms = [
        "election officer", "election duties", "election supervision",
        "voter registration", "voter eligibility", "voter requirements",
        "campaign finance", "campaign reporting", "campaign contribution",
        "ballot access", "ballot security", "ballot counting",
        "poll worker", "poll watcher", "polling place",
        "absentee voting", "early voting", "election recount",
        "candidate qualification", "candidate filing", "candidate disclosure"
    ]
    
    query_lower = q.lower()
    suggestions = []
    
    # Find terms that start with or contain the query
    for term in legal_terms:
        if query_lower in term.lower():
            suggestions.append(term)
    
    # Add query with common modifiers
    modifiers = ["requirements", "duties", "procedures", "violations", "penalties"]
    for modifier in modifiers:
        if modifier not in query_lower and len(suggestions) < limit:
            suggestions.append(f"{q} {modifier}")
    
    return {
        'query': q,
        'suggestions': suggestions[:limit]
    }


def main(
    host: str = "127.0.0.1",
    port: int = 8080,
    reload: bool = False,
    index_dir: str = "data/faiss"
):
    """Run the FastAPI server."""
    
    # Set the index directory as a global
    global INDEX_DIR
    INDEX_DIR = Path(index_dir)
    
    # Run the server
    uvicorn.run(
        "api:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info"
    )


if __name__ == "__main__":
    import typer
    typer.run(main)