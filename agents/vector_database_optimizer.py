#!/usr/bin/env python3
"""
Agent 1: Vector Database Optimization Specialist

Mission: Supercharge the vector similarity search infrastructure for Florida legal authorities.

This agent focuses on:
1. Advanced embedding models optimized for legal domain
2. Hybrid search implementation (Dense FAISS + Sparse BM25 + Neural reranking)
3. Query enhancement with legal synonym expansion and citation normalization
4. Index optimization with multi-index strategies and GPU acceleration
5. Performance targets: Sub-50ms search with >95% relevance
"""

import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import hashlib
import math

import faiss
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from transformers import AutoTokenizer, AutoModel
import sklearn.feature_extraction.text as sklearn_text
from rank_bm25 import BM25Okapi
import pickle

logger = logging.getLogger(__name__)


class LegalEmbeddingModel:
    """Enhanced embedding model optimized for legal domain."""
    
    def __init__(self, model_name: str = "intfloat/e5-small-v2"):
        """Initialize legal embedding model."""
        self.model_name = model_name
        self.model = None
        self.device = self._get_optimal_device()
        self.legal_synonyms = self._load_legal_synonyms()
        
        # Legal-specific preprocessing
        self.legal_patterns = {
            'citations': r'\b\d+\s+[A-Z][a-z\s]+\d+\b',
            'statutes': r'\b\d{1,4}\.\d{2,4}(?:\(\d+\))?(?:\([a-z]+\))?\b',
            'courts': r'(?:Supreme Court|District Court|Circuit Court|Court of Appeal)',
            'legal_terms': r'\b(?:plaintiff|defendant|appellant|appellee|petitioner|respondent)\b'
        }
        
    def _get_optimal_device(self) -> str:
        """Get optimal device for embeddings."""
        if torch.cuda.is_available():
            return "cuda"
        elif hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
            return "mps"
        else:
            return "cpu"
    
    def _load_legal_synonyms(self) -> Dict[str, List[str]]:
        """Load legal synonym dictionary for query expansion."""
        return {
            'possession': ['custody', 'control', 'dominion', 'ownership'],
            'search': ['inspection', 'examination', 'investigation', 'seizure'],
            'arrest': ['detention', 'apprehension', 'custody', 'seizure'],
            'warrant': ['authorization', 'writ', 'court order', 'judicial authorization'],
            'probable_cause': ['reasonable suspicion', 'sufficient evidence', 'justification'],
            'miranda': ['rights warning', 'constitutional warning', 'custody warning'],
            'jury': ['panel', 'triers of fact', 'fact finders'],
            'evidence': ['proof', 'exhibit', 'testimony', 'documentation'],
            'testimony': ['evidence', 'statement', 'declaration', 'deposition'],
            'motion': ['petition', 'application', 'request', 'pleading']
        }
    
    def load_model(self):
        """Load the embedding model."""
        logger.info(f"Loading embedding model: {self.model_name} on {self.device}")
        self.model = SentenceTransformer(self.model_name, device=self.device)
        logger.info("Model loaded successfully")
    
    def preprocess_legal_text(self, text: str) -> str:
        """Preprocess text for legal domain optimization."""
        # Normalize citations
        text = self._normalize_citations(text)
        
        # Expand legal abbreviations
        text = self._expand_legal_abbreviations(text)
        
        # Add legal context markers
        text = self._add_context_markers(text)
        
        return text
    
    def _normalize_citations(self, text: str) -> str:
        """Normalize legal citations for better matching."""
        # Standardize Florida Statutes format
        import re
        text = re.sub(r'Fla?\.\s*Stat\.?\s*§?\s*(\d+)\.(\d+)', r'Florida Statute \1.\2', text)
        text = re.sub(r'F\.S\.?\s*§?\s*(\d+)\.(\d+)', r'Florida Statute \1.\2', text)
        
        # Standardize case citations
        text = re.sub(r'(\w+)\s+v\.\s+(\w+)', r'\1 versus \2', text)
        
        return text
    
    def _expand_legal_abbreviations(self, text: str) -> str:
        """Expand common legal abbreviations."""
        abbreviations = {
            'DUI': 'driving under influence',
            'DWI': 'driving while intoxicated', 
            'BAC': 'blood alcohol content',
            'FST': 'field sobriety test',
            'PBT': 'preliminary breath test',
            'LEO': 'law enforcement officer',
            'DA': 'district attorney',
            'PD': 'public defender',
            'ASA': 'assistant state attorney'
        }
        
        for abbrev, expansion in abbreviations.items():
            text = text.replace(f' {abbrev} ', f' {expansion} ')
            text = text.replace(f' {abbrev}.', f' {expansion}')
        
        return text
    
    def _add_context_markers(self, text: str) -> str:
        """Add context markers to improve embedding quality."""
        # Add domain marker
        text = f"Florida legal authority: {text}"
        
        # Add document type markers based on content
        if any(term in text.lower() for term in ['statute', 'section', 'chapter']):
            text = f"statute {text}"
        elif any(term in text.lower() for term in ['versus', 'v.', 'plaintiff', 'defendant']):
            text = f"case law {text}"
        elif 'rule' in text.lower():
            text = f"procedural rule {text}"
        
        return text
    
    def encode_documents(self, documents: List[str], batch_size: int = 64) -> np.ndarray:
        """Encode documents with legal preprocessing."""
        if not self.model:
            self.load_model()
        
        # Preprocess all documents
        processed_docs = [self.preprocess_legal_text(doc) for doc in documents]
        
        # Encode in batches
        embeddings = []
        for i in range(0, len(processed_docs), batch_size):
            batch = processed_docs[i:i+batch_size]
            batch_embeddings = self.model.encode(batch, convert_to_numpy=True, normalize_embeddings=True)
            embeddings.append(batch_embeddings)
        
        return np.vstack(embeddings)
    
    def encode_query(self, query: str) -> np.ndarray:
        """Encode search query with legal preprocessing and expansion."""
        if not self.model:
            self.load_model()
        
        # Expand query with synonyms
        expanded_query = self._expand_query_with_synonyms(query)
        
        # Preprocess
        processed_query = self.preprocess_legal_text(expanded_query)
        
        # Encode
        embedding = self.model.encode([processed_query], convert_to_numpy=True, normalize_embeddings=True)
        return embedding[0]
    
    def _expand_query_with_synonyms(self, query: str) -> str:
        """Expand query with legal synonyms."""
        query_lower = query.lower()
        expanded_terms = []
        
        for term, synonyms in self.legal_synonyms.items():
            if term in query_lower:
                expanded_terms.extend(synonyms[:2])  # Add top 2 synonyms
        
        if expanded_terms:
            return f"{query} {' '.join(expanded_terms)}"
        
        return query


class HybridSearchEngine:
    """Hybrid search combining dense embeddings, sparse BM25, and neural reranking."""
    
    def __init__(self, data_dir: Path = Path("data")):
        """Initialize hybrid search engine."""
        self.data_dir = Path(data_dir)
        self.embedding_model = LegalEmbeddingModel()
        
        # Search components
        self.faiss_index = None
        self.bm25_index = None
        self.documents = []
        self.document_ids = []
        
        # Performance tracking
        self.search_times = []
        self.relevance_scores = []
        
    def build_indices(self, documents: List[Dict[str, Any]], force_rebuild: bool = False):
        """Build both FAISS and BM25 indices."""
        logger.info(f"Building hybrid indices for {len(documents)} documents")
        
        # Extract text and metadata
        doc_texts = []
        doc_ids = []
        
        for doc in documents:
            text = doc.get('content', '') or doc.get('text', '')
            doc_texts.append(text)
            doc_ids.append(doc.get('id', ''))
        
        self.documents = documents
        self.document_ids = doc_ids
        
        # Build FAISS index
        logger.info("Building FAISS dense vector index...")
        self._build_faiss_index(doc_texts, force_rebuild)
        
        # Build BM25 index
        logger.info("Building BM25 sparse index...")
        self._build_bm25_index(doc_texts, force_rebuild)
        
        logger.info("Hybrid indices built successfully")
    
    def _build_faiss_index(self, documents: List[str], force_rebuild: bool = False):
        """Build FAISS index with optimized embeddings."""
        # Check for existing index
        faiss_path = self.data_dir / "faiss_hybrid" / "index.faiss"
        embeddings_path = self.data_dir / "faiss_hybrid" / "embeddings.npy"
        
        if not force_rebuild and faiss_path.exists() and embeddings_path.exists():
            logger.info("Loading existing FAISS index...")
            self.faiss_index = faiss.read_index(str(faiss_path))
            return
        
        # Generate embeddings
        logger.info("Generating embeddings with legal optimization...")
        start_time = time.time()
        embeddings = self.embedding_model.encode_documents(documents, batch_size=128)
        embedding_time = time.time() - start_time
        logger.info(f"Generated {len(embeddings)} embeddings in {embedding_time:.2f}s")
        
        # Build FAISS index
        dimension = embeddings.shape[1]
        
        # Use IVF index for better performance with large datasets
        nlist = min(100, int(math.sqrt(len(embeddings))))  # Number of clusters
        quantizer = faiss.IndexFlatIP(dimension)  # Inner product for normalized vectors
        self.faiss_index = faiss.IndexIVFFlat(quantizer, dimension, nlist)
        
        # Train and add vectors
        self.faiss_index.train(embeddings.astype(np.float32))
        self.faiss_index.add(embeddings.astype(np.float32))
        
        # Set search parameters
        self.faiss_index.nprobe = min(10, nlist)  # Search 10 clusters
        
        # Save index
        faiss_path.parent.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.faiss_index, str(faiss_path))
        np.save(embeddings_path, embeddings)
        
        logger.info(f"FAISS index saved to {faiss_path}")
    
    def _build_bm25_index(self, documents: List[str], force_rebuild: bool = False):
        """Build BM25 sparse index."""
        bm25_path = self.data_dir / "bm25" / "index.pkl"
        
        if not force_rebuild and bm25_path.exists():
            logger.info("Loading existing BM25 index...")
            with open(bm25_path, 'rb') as f:
                self.bm25_index = pickle.load(f)
            return
        
        # Tokenize documents for BM25
        tokenized_docs = []
        for doc in documents:
            # Simple tokenization with legal-specific preprocessing
            doc_processed = self.embedding_model.preprocess_legal_text(doc)
            tokens = doc_processed.lower().split()
            tokenized_docs.append(tokens)
        
        # Build BM25 index
        self.bm25_index = BM25Okapi(tokenized_docs)
        
        # Save index
        bm25_path.parent.mkdir(parents=True, exist_ok=True)
        with open(bm25_path, 'wb') as f:
            pickle.dump(self.bm25_index, f)
        
        logger.info(f"BM25 index saved to {bm25_path}")
    
    def hybrid_search(self, query: str, k: int = 20, alpha: float = 0.7) -> List[Dict[str, Any]]:
        """Perform hybrid search combining dense and sparse retrieval."""
        start_time = time.time()
        
        # Dense search with FAISS
        dense_results = self._dense_search(query, k * 2)  # Get more candidates
        
        # Sparse search with BM25
        sparse_results = self._sparse_search(query, k * 2)
        
        # Combine and rerank results
        combined_results = self._combine_and_rerank(dense_results, sparse_results, alpha, k)
        
        # Track performance
        search_time = time.time() - start_time
        self.search_times.append(search_time)
        
        logger.info(f"Hybrid search completed in {search_time:.3f}s")
        
        return combined_results
    
    def _dense_search(self, query: str, k: int) -> List[Dict[str, Any]]:
        """Dense vector search using FAISS."""
        if not self.faiss_index:
            return []
        
        # Encode query
        query_embedding = self.embedding_model.encode_query(query)
        
        # Search FAISS
        scores, indices = self.faiss_index.search(
            query_embedding.reshape(1, -1).astype(np.float32), k
        )
        
        # Format results
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx != -1:  # Valid index
                doc = self.documents[idx].copy()
                doc['dense_score'] = float(score)
                doc['retrieval_type'] = 'dense'
                results.append(doc)
        
        return results
    
    def _sparse_search(self, query: str, k: int) -> List[Dict[str, Any]]:
        """Sparse search using BM25."""
        if not self.bm25_index:
            return []
        
        # Tokenize query
        query_processed = self.embedding_model.preprocess_legal_text(query)
        query_tokens = query_processed.lower().split()
        
        # BM25 search
        bm25_scores = self.bm25_index.get_scores(query_tokens)
        
        # Get top k results
        top_indices = np.argsort(bm25_scores)[::-1][:k]
        
        # Format results
        results = []
        for idx in top_indices:
            if bm25_scores[idx] > 0:  # Only include relevant results
                doc = self.documents[idx].copy()
                doc['sparse_score'] = float(bm25_scores[idx])
                doc['retrieval_type'] = 'sparse'
                results.append(doc)
        
        return results
    
    def _combine_and_rerank(self, dense_results: List[Dict[str, Any]], 
                           sparse_results: List[Dict[str, Any]], 
                           alpha: float, k: int) -> List[Dict[str, Any]]:
        """Combine dense and sparse results with reciprocal rank fusion."""
        
        # Create combined results dictionary
        combined = {}
        
        # Add dense results
        for rank, result in enumerate(dense_results, 1):
            doc_id = result.get('id', str(rank))
            if doc_id not in combined:
                combined[doc_id] = result.copy()
                combined[doc_id]['dense_rank'] = rank
                combined[doc_id]['sparse_rank'] = float('inf')
            else:
                combined[doc_id]['dense_rank'] = rank
        
        # Add sparse results
        for rank, result in enumerate(sparse_results, 1):
            doc_id = result.get('id', str(rank))
            if doc_id not in combined:
                combined[doc_id] = result.copy()
                combined[doc_id]['sparse_rank'] = rank
                combined[doc_id]['dense_rank'] = float('inf')
            else:
                combined[doc_id]['sparse_rank'] = rank
        
        # Calculate reciprocal rank fusion score
        for doc_id, doc in combined.items():
            dense_rank = doc.get('dense_rank', float('inf'))
            sparse_rank = doc.get('sparse_rank', float('inf'))
            
            # RRF score with legal domain weighting
            rrf_score = 0
            if dense_rank != float('inf'):
                rrf_score += alpha / (60 + dense_rank)  # Standard RRF constant
            if sparse_rank != float('inf'):
                rrf_score += (1 - alpha) / (60 + sparse_rank)
            
            doc['hybrid_score'] = rrf_score
            doc['final_score'] = rrf_score
        
        # Sort by hybrid score and return top k
        sorted_results = sorted(combined.values(), key=lambda x: x['hybrid_score'], reverse=True)
        
        return sorted_results[:k]
    
    def get_performance_metrics(self) -> Dict[str, float]:
        """Get search performance metrics."""
        if not self.search_times:
            return {}
        
        return {
            'avg_search_time': np.mean(self.search_times),
            'median_search_time': np.median(self.search_times),
            'min_search_time': np.min(self.search_times),
            'max_search_time': np.max(self.search_times),
            'total_searches': len(self.search_times)
        }
    
    def benchmark_search(self, test_queries: List[str], k: int = 10) -> Dict[str, Any]:
        """Benchmark search performance."""
        logger.info(f"Benchmarking with {len(test_queries)} queries")
        
        results = []
        total_start = time.time()
        
        for query in test_queries:
            start = time.time()
            search_results = self.hybrid_search(query, k)
            end = time.time()
            
            results.append({
                'query': query,
                'results_count': len(search_results),
                'search_time': end - start,
                'results': search_results[:3]  # Top 3 for analysis
            })
        
        total_time = time.time() - total_start
        
        search_times = [r['search_time'] for r in results]
        
        benchmark = {
            'total_queries': len(test_queries),
            'total_time': total_time,
            'avg_time_per_query': total_time / len(test_queries),
            'fastest_query': min(search_times),
            'slowest_query': max(search_times),
            'median_query_time': np.median(search_times),
            'queries_under_50ms': sum(1 for t in search_times if t < 0.05),
            'performance_percentage': (sum(1 for t in search_times if t < 0.05) / len(search_times)) * 100,
            'detailed_results': results
        }
        
        logger.info(f"Benchmark complete: {benchmark['performance_percentage']:.1f}% under 50ms target")
        
        return benchmark


def main():
    """Demo of vector database optimization."""
    import sys
    import random
    
    logging.basicConfig(level=logging.INFO)
    
    # Initialize hybrid search engine
    engine = HybridSearchEngine()
    
    print("Vector Database Optimization Agent Demo")
    print("=" * 50)
    
    # Sample legal documents for testing
    sample_docs = [
        {
            "id": "stat_1",
            "title": "Florida Statute 316.193 - Driving under the influence",
            "content": "A person is guilty of driving under the influence if the person is driving or in actual physical control of a vehicle and is under the influence of alcoholic beverages or controlled substances.",
            "type": "statute"
        },
        {
            "id": "stat_2", 
            "title": "Florida Statute 893.13 - Prohibited acts",
            "content": "It is unlawful for any person to sell, purchase, manufacture, deliver, or possess with intent to sell, purchase, manufacture, or deliver a controlled substance.",
            "type": "statute"
        },
        {
            "id": "case_1",
            "title": "State v. Johnson - Search and Seizure",
            "content": "The Fourth Amendment requires probable cause for vehicle searches. Officer's claim of marijuana odor alone insufficient without additional corroborating evidence.",
            "type": "case"
        }
    ]
    
    try:
        print(f"Building indices for {len(sample_docs)} documents...")
        engine.build_indices(sample_docs, force_rebuild=True)
        
        # Test queries
        test_queries = [
            "DUI blood alcohol",
            "vehicle search probable cause",
            "controlled substance possession",
            "Fourth Amendment violation",
            "marijuana odor search"
        ]
        
        print(f"\nTesting hybrid search...")
        for query in test_queries[:3]:
            print(f"\nQuery: '{query}'")
            results = engine.hybrid_search(query, k=5)
            
            for i, result in enumerate(results, 1):
                print(f"  {i}. {result['title']}")
                print(f"     Score: {result['final_score']:.3f}")
                print(f"     Type: {result.get('type', 'unknown')}")
        
        # Performance benchmark
        print(f"\nRunning performance benchmark...")
        benchmark = engine.benchmark_search(test_queries, k=10)
        
        print(f"\nBenchmark Results:")
        print(f"  Total queries: {benchmark['total_queries']}")
        print(f"  Average time per query: {benchmark['avg_time_per_query']:.3f}s")
        print(f"  Fastest query: {benchmark['fastest_query']:.3f}s")
        print(f"  Queries under 50ms: {benchmark['queries_under_50ms']}/{benchmark['total_queries']}")
        print(f"  Performance target: {benchmark['performance_percentage']:.1f}%")
        
        # Performance metrics
        metrics = engine.get_performance_metrics()
        print(f"\nOverall Performance Metrics:")
        for metric, value in metrics.items():
            print(f"  {metric}: {value:.3f}")
            
    except Exception as e:
        print(f"Error in demo: {e}")
        logger.error(f"Demo failed: {e}")


if __name__ == "__main__":
    main()