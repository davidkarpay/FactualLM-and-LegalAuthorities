#!/usr/bin/env python3
"""
Unified Legal RAG System for Florida Legal Documents

Integrates all document types:
- U.S. Constitution (65 provisions) - FAISS indexed
- Florida Constitution (295 provisions) - FAISS indexed
- Florida Statutes (24,745 documents) - FAISS indexed
- Court Opinions (74 documents) - FAISS indexed  
- Jury Instructions (19 documents) - FAISS indexed
- Criminal Procedure Rules (113 documents) - FAISS indexed

Provides unified search interface for RAG system integration.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple, Union
import re

# Try to import FAISS components - fallback gracefully if unavailable
try:
    import faiss
    import numpy as np
    HAS_FAISS = True
except ImportError:
    HAS_FAISS = False

# Try to import sentence transformers for embedding generation
try:
    from sentence_transformers import SentenceTransformer
    HAS_EMBEDDINGS = True
except ImportError:
    HAS_EMBEDDINGS = False


@dataclass
class SearchResult:
    """Unified search result across all legal document types."""
    doc_id: str
    doc_type: str  # 'statute', 'opinion', 'jury_instruction', 'criminal_rule'
    title: str
    content: str
    score: float
    metadata: Dict[str, Any]
    cross_references: List[str] = None


class UnifiedLegalRAG:
    """Unified search and RAG system for all Florida legal documents."""
    
    def __init__(self, data_dir: Path = Path("data")):
        self.data_dir = Path(data_dir)
        self.indices = {}
        self.documents = {}
        self.metadata = {}
        
        # Load all available indices and documents
        self._load_all_indices()
        
    def _load_all_indices(self):
        """Load all available legal document indices."""
        print("Loading unified legal document indices...")
        
        # Load FAISS indices (if available)
        if HAS_FAISS:
            self._load_faiss_constitutions()  # Load constitutions first (highest precedence)
            self._load_faiss_statutes()
            self._load_faiss_opinions()
        
        # Load embedding-ready documents
        self._load_embedding_ready_documents()
        
        # Load raw documents for fallback search
        self._load_raw_documents()
        
        print(f"✓ Loaded indices for {len(self.documents)} document collections")
    
    def _load_faiss_constitutions(self):
        """Load FAISS-indexed U.S. and Florida Constitutions."""
        # Load U.S. Constitution
        us_const_dir = self.data_dir / "faiss_legal" / "us_constitution"
        if us_const_dir.exists():
            try:
                index_file = us_const_dir / "index.faiss"
                if index_file.exists() and HAS_FAISS:
                    self.indices["us_constitution"] = faiss.read_index(str(index_file))
                
                docs_file = us_const_dir / "documents.jsonl"
                if docs_file.exists():
                    docs = []
                    with open(docs_file, 'r') as f:
                        for line in f:
                            docs.append(json.loads(line.strip()))
                    self.documents["us_constitution"] = docs
                
                meta_file = us_const_dir / "meta.json"
                if meta_file.exists():
                    with open(meta_file, 'r') as f:
                        self.metadata["us_constitution"] = json.load(f)
                
                print(f"✓ Loaded U.S. Constitution: {len(self.documents.get('us_constitution', []))} provisions")
            except Exception as e:
                print(f"Warning: Failed to load U.S. Constitution index: {e}")
        
        # Load Florida Constitution
        fl_const_dir = self.data_dir / "faiss_legal" / "florida_constitution"
        if fl_const_dir.exists():
            try:
                index_file = fl_const_dir / "index.faiss"
                if index_file.exists() and HAS_FAISS:
                    self.indices["florida_constitution"] = faiss.read_index(str(index_file))
                
                docs_file = fl_const_dir / "documents.jsonl"
                if docs_file.exists():
                    docs = []
                    with open(docs_file, 'r') as f:
                        for line in f:
                            docs.append(json.loads(line.strip()))
                    self.documents["florida_constitution"] = docs
                
                meta_file = fl_const_dir / "meta.json"
                if meta_file.exists():
                    with open(meta_file, 'r') as f:
                        self.metadata["florida_constitution"] = json.load(f)
                
                print(f"✓ Loaded Florida Constitution: {len(self.documents.get('florida_constitution', []))} provisions")
            except Exception as e:
                print(f"Warning: Failed to load Florida Constitution index: {e}")
    
    def _load_faiss_statutes(self):
        """Load FAISS-indexed Florida Statutes."""
        statutes_dir = self.data_dir / "statutes" / "faiss"
        if not statutes_dir.exists():
            return
            
        try:
            # Load FAISS index
            index_file = statutes_dir / "index.faiss"
            if index_file.exists():
                self.indices["statutes"] = faiss.read_index(str(index_file))
            
            # Load documents
            docs_file = statutes_dir / "documents.jsonl"
            if docs_file.exists():
                docs = []
                with open(docs_file, 'r') as f:
                    for line in f:
                        docs.append(json.loads(line.strip()))
                self.documents["statutes"] = docs
            
            # Load metadata
            meta_file = statutes_dir / "meta.json"
            if meta_file.exists():
                with open(meta_file, 'r') as f:
                    self.metadata["statutes"] = json.load(f)
            
            print(f"✓ Loaded FAISS statutes: {len(self.documents.get('statutes', []))} documents")
            
        except Exception as e:
            print(f"Warning: Failed to load statutes FAISS index: {e}")
    
    def _load_faiss_opinions(self):
        """Load FAISS-indexed Court Opinions."""
        opinions_dir = self.data_dir / "opinions" / "faiss"
        if not opinions_dir.exists():
            return
            
        try:
            # Load FAISS index
            index_file = opinions_dir / "index.faiss"
            if index_file.exists():
                self.indices["opinions"] = faiss.read_index(str(index_file))
            
            # Load documents
            docs_file = opinions_dir / "documents.jsonl"
            if docs_file.exists():
                docs = []
                with open(docs_file, 'r') as f:
                    for line in f:
                        docs.append(json.loads(line.strip()))
                self.documents["opinions"] = docs
            
            # Load metadata
            meta_file = opinions_dir / "meta.json"
            if meta_file.exists():
                with open(meta_file, 'r') as f:
                    self.metadata["opinions"] = json.load(f)
            
            print(f"✓ Loaded FAISS opinions: {len(self.documents.get('opinions', []))} documents")
            
        except Exception as e:
            print(f"Warning: Failed to load opinions FAISS index: {e}")
    
    def _load_embedding_ready_documents(self):
        """Load embedding-ready jury instructions and criminal rules with FAISS indices."""
        # Load jury instructions
        jury_dir = self.data_dir / "faiss_legal" / "jury_instructions"
        if jury_dir.exists():
            docs_file = jury_dir / "documents.jsonl"
            index_file = jury_dir / "index.faiss"
            
            if docs_file.exists():
                docs = []
                with open(docs_file, 'r') as f:
                    for line in f:
                        docs.append(json.loads(line.strip()))
                self.documents["jury_instructions"] = docs
                
                # Load FAISS index if available
                if HAS_FAISS and index_file.exists():
                    try:
                        self.indices["jury_instructions"] = faiss.read_index(str(index_file))
                        print(f"✓ Loaded FAISS jury instructions: {len(docs)} documents")
                    except Exception as e:
                        print(f"Warning: Failed to load jury instructions FAISS index: {e}")
                        print(f"✓ Loaded jury instructions: {len(docs)} documents (text search only)")
                else:
                    print(f"✓ Loaded jury instructions: {len(docs)} documents (text search only)")
                
                # Load metadata
                meta_file = jury_dir / "meta.json"
                if meta_file.exists():
                    with open(meta_file, 'r') as f:
                        self.metadata["jury_instructions"] = json.load(f)
        
        # Load criminal procedure rules
        rules_dir = self.data_dir / "faiss_legal" / "criminal_rules"
        if rules_dir.exists():
            docs_file = rules_dir / "documents.jsonl"
            index_file = rules_dir / "index.faiss"
            
            if docs_file.exists():
                docs = []
                with open(docs_file, 'r') as f:
                    for line in f:
                        docs.append(json.loads(line.strip()))
                self.documents["criminal_rules"] = docs
                
                # Load FAISS index if available
                if HAS_FAISS and index_file.exists():
                    try:
                        self.indices["criminal_rules"] = faiss.read_index(str(index_file))
                        print(f"✓ Loaded FAISS criminal rules: {len(docs)} documents")
                    except Exception as e:
                        print(f"Warning: Failed to load criminal rules FAISS index: {e}")
                        print(f"✓ Loaded criminal rules: {len(docs)} documents (text search only)")
                else:
                    print(f"✓ Loaded criminal rules: {len(docs)} documents (text search only)")
                
                # Load metadata
                meta_file = rules_dir / "meta.json"
                if meta_file.exists():
                    with open(meta_file, 'r') as f:
                        self.metadata["criminal_rules"] = json.load(f)
    
    def _load_raw_documents(self):
        """Load raw document files for fallback text search."""
        # This provides fallback when FAISS is not available
        pass
    
    def search_all_types(self, query: str, max_results_per_type: int = 5, 
                        doc_types: List[str] = None) -> List[SearchResult]:
        """Search across all legal document types."""
        if doc_types is None:
            # Include all available document types, prioritizing constitutional sources
            doc_types = []
            if "us_constitution" in self.documents:
                doc_types.append("us_constitution")
            if "florida_constitution" in self.documents:
                doc_types.append("florida_constitution")
            doc_types.extend(["statutes", "opinions", "jury_instructions", "criminal_rules"])
        
        all_results = []
        
        for doc_type in doc_types:
            if doc_type in self.documents:
                if HAS_FAISS and doc_type in self.indices:
                    # Use FAISS search for all indexed types (including new jury instructions and criminal rules)
                    results = self._faiss_search(doc_type, query, max_results_per_type)
                else:
                    # Use text search for non-indexed documents
                    results = self._text_search(doc_type, query, max_results_per_type)
                
                all_results.extend(results)
        
        # Sort by relevance score and return top results
        all_results.sort(key=lambda x: x.score, reverse=True)
        return all_results[:max_results_per_type * len(doc_types)]
    
    def _faiss_search(self, doc_type: str, query: str, max_results: int) -> List[SearchResult]:
        """Search using FAISS index (for statutes and opinions)."""
        if not HAS_EMBEDDINGS:
            print(f"Warning: Cannot perform FAISS search - sentence-transformers not available")
            return []
        
        try:
            # Initialize model (should match the one used for indexing)
            model = SentenceTransformer("intfloat/e5-small-v2")
            
            # Generate query embedding
            query_embedding = model.encode([query], normalize_embeddings=True)
            
            # Search FAISS index
            index = self.indices[doc_type]
            scores, indices = index.search(query_embedding.astype('float32'), max_results)
            
            # Convert to SearchResult objects
            results = []
            documents = self.documents[doc_type]
            
            for i, (score, doc_idx) in enumerate(zip(scores[0], indices[0])):
                if doc_idx >= len(documents):
                    continue
                    
                doc = documents[doc_idx]
                
                # Handle different document ID field names
                doc_id = doc.get('doc_id', doc.get('id', f"{doc_type}_{doc_idx}"))
                
                # Handle different content field structures
                title = doc.get('title', doc.get('content', 'Untitled'))
                content = doc.get('full_content', doc.get('content', ''))
                
                # For constitutional documents, get title from metadata if content is just title
                if doc_type in ['us_constitution', 'florida_constitution']:
                    metadata = doc.get('metadata', {})
                    if metadata:
                        title = metadata.get('title', title)
                        # Use citation as additional context
                        citation = metadata.get('citation', '')
                        if citation:
                            title = f"{citation}: {title}" if title != citation else title
                
                result = SearchResult(
                    doc_id=doc_id,
                    doc_type=doc_type,
                    title=title,
                    content=content,
                    score=float(score),
                    metadata=doc.get('metadata', {}),
                    cross_references=doc.get('cross_references', [])
                )
                results.append(result)
            
            return results
            
        except Exception as e:
            print(f"Warning: FAISS search failed for {doc_type}: {e}")
            return []
    
    def _text_search(self, doc_type: str, query: str, max_results: int) -> List[SearchResult]:
        """Fallback text search for documents without FAISS indices."""
        documents = self.documents.get(doc_type, [])
        if not documents:
            return []
        
        query_lower = query.lower()
        query_terms = query_lower.split()
        
        scored_docs = []
        
        for doc in documents:
            score = self._calculate_text_score(doc, query_lower, query_terms)
            if score > 0:
                # Handle different document field structures
                doc_id = doc.get('doc_id', doc.get('id', f"{doc_type}_unknown"))
                title = doc.get('title', doc.get('content', 'Untitled'))
                content = doc.get('full_content', doc.get('content', ''))
                
                # For constitutional documents, enhance title with citation
                if doc_type in ['us_constitution', 'florida_constitution']:
                    metadata = doc.get('metadata', {})
                    if metadata:
                        title = metadata.get('title', title)
                        citation = metadata.get('citation', '')
                        if citation:
                            title = f"{citation}: {title}" if title != citation else title
                
                result = SearchResult(
                    doc_id=doc_id,
                    doc_type=doc_type,
                    title=title,
                    content=content,
                    score=score,
                    metadata=doc.get('metadata', {}),
                    cross_references=doc.get('cross_references', [])
                )
                scored_docs.append(result)
        
        # Sort by score and return top results
        scored_docs.sort(key=lambda x: x.score, reverse=True)
        return scored_docs[:max_results]
    
    def _calculate_text_score(self, doc: Dict, query_lower: str, query_terms: List[str]) -> float:
        """Calculate relevance score for text-based search."""
        score = 0.0
        
        title = doc.get('title', '').lower()
        content = doc.get('content', '').lower()
        
        # Exact phrase match in title (highest weight)
        if query_lower in title:
            score += 2.0
        
        # Exact phrase match in content
        if query_lower in content:
            score += 1.0
        
        # Individual term matches
        for term in query_terms:
            if term in title:
                score += 0.5
            if term in content:
                score += 0.2
        
        # Legal-specific enhancements
        doc_type = doc.get('doc_type', '')
        
        # Rule number matching for criminal rules
        if doc_type == 'criminal_rule' and 'metadata' in doc:
            rule_number = doc['metadata'].get('rule_number', '').lower()
            if query_lower == rule_number or query_lower.replace('rule ', '') == rule_number:
                score += 3.0
        
        # Instruction ID matching for jury instructions
        if doc_type == 'jury_instruction' and 'metadata' in doc:
            instruction_id = doc['metadata'].get('instruction_id', '').lower()
            if query_lower == instruction_id:
                score += 3.0
        
        return score
    
    def get_related_documents(self, doc_id: str, doc_type: str, max_results: int = 5) -> List[SearchResult]:
        """Find documents related to a given document via cross-references."""
        # Find the source document
        source_doc = None
        for doc in self.documents.get(doc_type, []):
            if doc.get('doc_id') == doc_id or doc.get('id') == doc_id:
                source_doc = doc
                break
        
        if not source_doc:
            return []
        
        # Extract cross-references
        cross_refs = []
        metadata = source_doc.get('metadata', {})
        
        # Add various types of cross-references
        cross_refs.extend(metadata.get('cross_references', []))
        cross_refs.extend(metadata.get('statutes_referenced', []))
        cross_refs.extend(metadata.get('related_rules', []))
        
        # Search for related documents
        related_results = []
        for ref in cross_refs[:10]:  # Limit to prevent excessive searches
            results = self.search_all_types(ref, max_results_per_type=2)
            related_results.extend(results)
        
        # Remove duplicates and source document
        seen_ids = {doc_id}
        filtered_results = []
        for result in related_results:
            if result.doc_id not in seen_ids:
                filtered_results.append(result)
                seen_ids.add(result.doc_id)
        
        # Sort by relevance and return top results
        filtered_results.sort(key=lambda x: x.score, reverse=True)
        return filtered_results[:max_results]
    
    def get_rag_context(self, query: str, max_context_docs: int = 3) -> Dict[str, Any]:
        """Get structured context for RAG system integration."""
        # Primary search results
        primary_results = self.search_all_types(query, max_results_per_type=2)
        
        # Get related documents for top results
        related_results = []
        for result in primary_results[:2]:
            related = self.get_related_documents(result.doc_id, result.doc_type, max_results=2)
            related_results.extend(related)
        
        # Combine and deduplicate
        all_results = primary_results + related_results
        seen_ids = set()
        unique_results = []
        for result in all_results:
            if result.doc_id not in seen_ids:
                unique_results.append(result)
                seen_ids.add(result.doc_id)
        
        # Sort by relevance and limit
        unique_results.sort(key=lambda x: x.score, reverse=True)
        context_docs = unique_results[:max_context_docs]
        
        # Structure for RAG system
        return {
            "query": query,
            "context_documents": [
                {
                    "id": doc.doc_id,
                    "type": doc.doc_type,
                    "title": doc.title,
                    "content": doc.content[:2000],  # Limit for context window
                    "score": doc.score,
                    "metadata": doc.metadata
                }
                for doc in context_docs
            ],
            "document_types_searched": list(self.documents.keys()),
            "total_available_docs": sum(len(docs) for docs in self.documents.values()),
            "search_method": "hybrid_text_faiss" if HAS_FAISS else "text_only"
        }
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get status of the unified legal search system."""
        status = {
            "available_document_types": list(self.documents.keys()),
            "document_counts": {
                doc_type: len(docs) for doc_type, docs in self.documents.items()
            },
            "total_documents": sum(len(docs) for docs in self.documents.values()),
            "faiss_available": HAS_FAISS,
            "embeddings_available": HAS_EMBEDDINGS,
            "faiss_indices": list(self.indices.keys()),
            "search_capabilities": {
                "vector_search": HAS_FAISS and HAS_EMBEDDINGS,
                "text_search": True,
                "cross_reference_search": True,
                "rag_context_generation": True
            }
        }
        
        return status


def main():
    """Demo the unified legal RAG system."""
    print("🏛️  Unified Florida Legal RAG System")
    print("=" * 50)
    
    # Initialize the system
    rag_system = UnifiedLegalRAG()
    
    # Show system status
    status = rag_system.get_system_status()
    print(f"\n📊 System Status:")
    print(f"  Total documents: {status['total_documents']}")
    for doc_type, count in status['document_counts'].items():
        print(f"  {doc_type}: {count}")
    print(f"  FAISS available: {status['faiss_available']}")
    print(f"  Vector search: {status['search_capabilities']['vector_search']}")
    
    # Demo searches
    demo_queries = [
        "search and seizure",
        "jury instruction murder",
        "rule 3.190",
        "probable cause"
    ]
    
    print(f"\n🔍 Demo Searches:")
    for query in demo_queries:
        print(f"\n--- Query: '{query}' ---")
        results = rag_system.search_all_types(query, max_results_per_type=2)
        
        for i, result in enumerate(results[:3]):
            print(f"{i+1}. [{result.doc_type}] {result.title}")
            print(f"   Score: {result.score:.3f}")
            print(f"   Preview: {result.content[:100]}...")
    
    # Demo RAG context
    print(f"\n🤖 RAG Context Example:")
    rag_context = rag_system.get_rag_context("Miranda rights", max_context_docs=2)
    print(f"Query: {rag_context['query']}")
    print(f"Context documents: {len(rag_context['context_documents'])}")
    for i, doc in enumerate(rag_context['context_documents']):
        print(f"  {i+1}. [{doc['type']}] {doc['title']} (score: {doc['score']:.3f})")


if __name__ == "__main__":
    main()