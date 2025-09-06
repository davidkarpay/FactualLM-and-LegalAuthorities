#!/usr/bin/env python3
"""
Hybrid Legal Search Engine

Combines multiple search methodologies for optimal legal document retrieval:

1. **Vector Similarity Search** (when FAISS available)
   - Semantic similarity using E5-small-v2 embeddings
   - Handles conceptual queries and synonyms

2. **Keyword/BM25 Text Search** 
   - Exact term matching with legal-specific scoring
   - Rule numbers, statute citations, case names

3. **Knowledge Graph Traversal**
   - Relationship-based document discovery
   - Cross-reference following and legal pathway analysis

4. **Legal Precedence Weighting**
   - Constitutional provisions (highest precedence)
   - Statutes and rules (medium precedence) 
   - Opinions and instructions (contextual precedence)

5. **Legal Authority Hierarchy**
   - Florida Constitution > Florida Statutes > Court Rules > Case Law > Jury Instructions

Provides unified scoring that balances semantic relevance with legal authority.
"""

import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple, Set
import re

from unified_legal_rag import UnifiedLegalRAG, SearchResult
from legal_knowledge_graph import LegalKnowledgeGraph


@dataclass 
class HybridSearchResult:
    """Enhanced search result with hybrid scoring breakdown."""
    doc_id: str
    doc_type: str
    title: str
    content: str
    total_score: float
    
    # Score components
    vector_score: float = 0.0
    keyword_score: float = 0.0
    graph_score: float = 0.0
    precedence_score: float = 0.0
    
    # Legal metadata
    legal_authority_level: int = 5  # 1=highest, 5=lowest
    cross_references: List[str] = None
    metadata: Dict[str, Any] = None
    
    # Search explanation
    match_reasons: List[str] = None


class HybridLegalSearchEngine:
    """Advanced hybrid search engine for Florida legal documents."""
    
    def __init__(self, data_dir: Path = Path("data")):
        self.data_dir = Path(data_dir) 
        
        # Initialize component systems
        print("Initializing hybrid legal search engine...")
        self.rag_system = UnifiedLegalRAG(data_dir)
        self.knowledge_graph = LegalKnowledgeGraph(data_dir)
        
        # Legal authority hierarchy (1=highest precedence, 7=lowest)
        self.authority_hierarchy = {
            "us_constitution": 1,       # U.S. Constitution - supreme law
            "florida_constitution": 2,  # Florida Constitution
            "constitution": 2,          # Generic constitution reference
            "statute": 3,               # Florida Statutes
            "statutes": 3,              # Alternative name
            "criminal_rule": 4,         # Court rules
            "criminal_rules": 4,        # Alternative name
            "opinion": 5,               # Court opinions/case law
            "opinions": 5,              # Alternative name
            "jury_instruction": 6,      # Jury instructions
            "jury_instructions": 6      # Alternative name
        }
        
        # Keyword scoring weights for legal document types
        self.keyword_weights = {
            "exact_citation": 3.0,      # "Rule 3.190", "§ 123.45"
            "title_match": 2.5,        # Query matches document title
            "metadata_match": 2.0,     # Rule number, instruction ID
            "content_phrase": 1.5,     # Exact phrase in content
            "content_terms": 1.0,      # Individual terms in content
            "fuzzy_match": 0.5         # Similar/related terms
        }
        
        # Legal concept patterns for enhanced matching
        self.legal_patterns = {
            "statute_citation": re.compile(r'(?:§|[Ss]ection)\s*(\d+\.?\d*)', re.IGNORECASE),
            "rule_citation": re.compile(r'[Rr]ule\s+(\d+\.\d+)', re.IGNORECASE),
            "instruction_citation": re.compile(r'[Ii]nstruction\s+(\d+\.\d+)', re.IGNORECASE),
            "case_citation": re.compile(r'([A-Z][a-z]+\s+v\.?\s+[A-Z][a-z]+)', re.IGNORECASE),
            "constitutional_ref": re.compile(r'[Cc]onstitution(?:al)?|[Aa]mendment', re.IGNORECASE)
        }
        
        print(f"✓ Hybrid search engine initialized")
        print(f"  Document collections: {len(self.rag_system.documents)}")
        print(f"  Knowledge graph: {len(self.knowledge_graph.relationships)} relationships")
    
    def search(self, query: str, max_results: int = 10, 
              search_types: List[str] = None, boost_authority: bool = True) -> List[HybridSearchResult]:
        """
        Perform hybrid search combining multiple methodologies.
        
        Args:
            query: Search query
            max_results: Maximum results to return
            search_types: List of search types to use ['vector', 'keyword', 'graph']
            boost_authority: Whether to boost results based on legal authority level
        """
        
        if search_types is None:
            search_types = ['vector', 'keyword', 'graph'] if self._has_vector_capability() else ['keyword', 'graph']
        
        all_results = []
        query_analysis = self._analyze_query(query)
        
        print(f"🔍 Executing hybrid search for: '{query}'")
        print(f"   Query type: {query_analysis['query_type']}")
        print(f"   Search methods: {', '.join(search_types)}")
        
        # 1. Vector similarity search (if available and requested)
        if 'vector' in search_types and self._has_vector_capability():
            vector_results = self._vector_search(query, max_results * 2)
            all_results.extend(vector_results)
            print(f"   Vector search: {len(vector_results)} results")
        
        # 2. Keyword/BM25 search
        if 'keyword' in search_types:
            keyword_results = self._keyword_search(query, query_analysis, max_results * 2)
            all_results.extend(keyword_results)
            print(f"   Keyword search: {len(keyword_results)} results")
        
        # 3. Knowledge graph traversal
        if 'graph' in search_types:
            graph_results = self._graph_search(query, query_analysis, max_results)
            all_results.extend(graph_results)
            print(f"   Graph search: {len(graph_results)} results")
        
        # Merge and deduplicate results
        merged_results = self._merge_results(all_results)
        
        # Apply legal precedence weighting
        if boost_authority:
            for result in merged_results:
                result.precedence_score = self._calculate_precedence_score(result)
                result.total_score += result.precedence_score
        
        # Re-rank and return top results
        merged_results.sort(key=lambda x: x.total_score, reverse=True)
        final_results = merged_results[:max_results]
        
        # Add match explanations
        for result in final_results:
            result.match_reasons = self._generate_match_explanation(query, query_analysis, result)
        
        print(f"   Final results: {len(final_results)} (merged from {len(all_results)} candidates)")
        
        return final_results
    
    def _analyze_query(self, query: str) -> Dict[str, Any]:
        """Analyze query to determine search strategy and extract legal references."""
        
        query_lower = query.lower()
        analysis = {
            "original_query": query,
            "query_lower": query_lower,
            "query_type": "general",
            "legal_citations": [],
            "key_terms": [],
            "intent": "research"
        }
        
        # Extract legal citations
        for pattern_name, pattern in self.legal_patterns.items():
            matches = pattern.findall(query)
            if matches:
                analysis["legal_citations"].extend([(pattern_name, match) for match in matches])
        
        # Determine query type
        if "rule" in query_lower or "criminal procedure" in query_lower:
            analysis["query_type"] = "procedural_rule"
        elif "jury instruction" in query_lower or "instruction" in query_lower:
            analysis["query_type"] = "jury_instruction" 
        elif any(term in query_lower for term in ["statute", "§", "section"]):
            analysis["query_type"] = "statutory"
        elif any(term in query_lower for term in ["case", " v ", " v. ", "court"]):
            analysis["query_type"] = "case_law"
        elif any(term in query_lower for term in ["constitutional", "amendment", "due process"]):
            analysis["query_type"] = "constitutional"
        
        # Extract key terms (remove stop words)
        stop_words = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "by", "from", "about", "what", "when", "where", "how", "why", "is", "are", "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did", "will", "would", "could", "should", "may", "might", "can"}
        words = re.findall(r'\b\w+\b', query_lower)
        analysis["key_terms"] = [word for word in words if word not in stop_words and len(word) > 2]
        
        return analysis
    
    def _has_vector_capability(self) -> bool:
        """Check if vector search is available."""
        try:
            import faiss
            from sentence_transformers import SentenceTransformer
            return True
        except ImportError:
            return False
    
    def _vector_search(self, query: str, max_results: int) -> List[HybridSearchResult]:
        """Perform vector similarity search using FAISS indices."""
        
        if not self._has_vector_capability():
            print(f"Warning: Cannot perform vector search - libraries not available")
            return []
        
        results = []
        
        # Use the RAG system's FAISS search capability
        rag_results = self.rag_system.search_all_types(query, max_results_per_type=max_results//2)
        
        # Convert RAG results to HybridSearchResult format
        for rag_result in rag_results:
            if hasattr(rag_result, 'score') and rag_result.score > 0:
                result = HybridSearchResult(
                    doc_id=rag_result.doc_id,
                    doc_type=rag_result.doc_type,
                    title=rag_result.title,
                    content=rag_result.content,
                    total_score=rag_result.score,
                    vector_score=rag_result.score,
                    legal_authority_level=self.authority_hierarchy.get(rag_result.doc_type, 5),
                    cross_references=rag_result.cross_references or [],
                    metadata=rag_result.metadata or {},
                    match_reasons=[f"Vector similarity: {rag_result.score:.2f}"]
                )
                results.append(result)
        
        return results
    
    def _keyword_search(self, query: str, query_analysis: Dict, max_results: int) -> List[HybridSearchResult]:
        """Perform enhanced keyword search with legal-specific scoring."""
        
        results = []
        query_lower = query_analysis["query_lower"]
        key_terms = query_analysis["key_terms"]
        legal_citations = query_analysis["legal_citations"]
        
        for doc_type, documents in self.rag_system.documents.items():
            for doc in documents:
                doc_id = doc.get('doc_id', doc.get('id', ''))
                title = doc.get('title', '').lower()
                content = doc.get('content', '').lower()
                metadata = doc.get('metadata', {})
                
                score = 0.0
                match_reasons = []
                
                # 1. Exact citation matching (highest priority)
                for citation_type, citation in legal_citations:
                    if citation_type == "rule_citation" and doc_type == "criminal_rule":
                        rule_number = metadata.get('rule_number', '').lower()
                        if citation.lower() in rule_number:
                            score += self.keyword_weights["exact_citation"]
                            match_reasons.append(f"Exact rule citation: {citation}")
                    
                    elif citation_type == "instruction_citation" and doc_type == "jury_instruction":
                        instruction_id = metadata.get('instruction_id', '').lower()
                        if citation.lower() in instruction_id:
                            score += self.keyword_weights["exact_citation"]
                            match_reasons.append(f"Exact instruction citation: {citation}")
                
                # 2. Title matching
                if query_lower in title:
                    score += self.keyword_weights["title_match"]
                    match_reasons.append("Query matches document title")
                
                # 3. Metadata field matching
                for field in ['rule_number', 'instruction_id', 'chapter', 'section']:
                    field_value = str(metadata.get(field, '')).lower()
                    if field_value and query_lower in field_value:
                        score += self.keyword_weights["metadata_match"]
                        match_reasons.append(f"Query matches {field}")
                
                # 4. Content phrase matching
                if query_lower in content:
                    score += self.keyword_weights["content_phrase"]
                    match_reasons.append("Exact phrase match in content")
                
                # 5. Individual term matching with TF-IDF-like scoring
                for term in key_terms:
                    term_count_title = title.count(term)
                    term_count_content = content.count(term)
                    
                    if term_count_title > 0:
                        score += self.keyword_weights["content_terms"] * math.log(1 + term_count_title) * 2
                        match_reasons.append(f"Term '{term}' in title")
                    
                    if term_count_content > 0:
                        # Boost rare terms more than common terms
                        term_boost = min(3.0, 10.0 / max(1, term_count_content))
                        score += self.keyword_weights["content_terms"] * term_boost
                        if f"Term '{term}' in content" not in match_reasons:
                            match_reasons.append(f"Term '{term}' in content")
                
                # 6. Legal-specific boosts
                if doc_type == "criminal_rule" and query_analysis["query_type"] == "procedural_rule":
                    score *= 1.5  # Boost procedural rules for procedural queries
                elif doc_type == "jury_instruction" and query_analysis["query_type"] == "jury_instruction":
                    score *= 1.5  # Boost jury instructions for instruction queries
                
                # Create result if score is meaningful
                if score > 0.1:
                    result = HybridSearchResult(
                        doc_id=doc_id,
                        doc_type=doc_type,
                        title=doc.get('title', 'Untitled'),
                        content=doc.get('content', ''),
                        total_score=score,
                        keyword_score=score,
                        legal_authority_level=self.authority_hierarchy.get(doc_type, 5),
                        cross_references=metadata.get('cross_references', []),
                        metadata=metadata,
                        match_reasons=match_reasons
                    )
                    results.append(result)
        
        # Sort by score and return top results
        results.sort(key=lambda x: x.keyword_score, reverse=True)
        return results[:max_results]
    
    def _graph_search(self, query: str, query_analysis: Dict, max_results: int) -> List[HybridSearchResult]:
        """Perform knowledge graph-based search."""
        
        results = []
        
        # First, find seed documents using keyword search
        seed_results = self._keyword_search(query, query_analysis, max_results // 2)
        
        # Then, explore related documents through the knowledge graph
        for seed_result in seed_results[:3]:  # Use top 3 as seeds
            related_docs = self.knowledge_graph.get_related_documents(
                seed_result.doc_id, max_results=5, min_strength=0.3
            )
            
            for related_id, relationship_strength, relationship_type in related_docs:
                # Find the actual document
                related_doc = self._find_document_by_id(related_id)
                if related_doc:
                    # Score based on relationship strength and seed relevance
                    graph_score = seed_result.keyword_score * relationship_strength * 0.5
                    
                    result = HybridSearchResult(
                        doc_id=related_id,
                        doc_type=related_doc.get('doc_type', 'unknown'),
                        title=related_doc.get('title', 'Untitled'),
                        content=related_doc.get('content', ''),
                        total_score=graph_score,
                        graph_score=graph_score,
                        legal_authority_level=self.authority_hierarchy.get(related_doc.get('doc_type', 'unknown'), 5),
                        cross_references=related_doc.get('metadata', {}).get('cross_references', []),
                        metadata=related_doc.get('metadata', {}),
                        match_reasons=[f"Related to {seed_result.doc_id} via {relationship_type}"]
                    )
                    results.append(result)
        
        # Sort by graph score
        results.sort(key=lambda x: x.graph_score, reverse=True)
        return results[:max_results]
    
    def _find_document_by_id(self, doc_id: str) -> Optional[Dict]:
        """Find a document by its ID across all collections."""
        for doc_type, documents in self.rag_system.documents.items():
            for doc in documents:
                if doc.get('doc_id') == doc_id or doc.get('id') == doc_id:
                    return {**doc, 'doc_type': doc_type}
        return None
    
    def _merge_results(self, all_results: List[HybridSearchResult]) -> List[HybridSearchResult]:
        """Merge results from different search methods, combining scores for duplicates."""
        
        result_map = {}
        
        for result in all_results:
            if result.doc_id in result_map:
                # Combine scores from multiple search methods
                existing = result_map[result.doc_id]
                existing.total_score = max(existing.total_score, result.total_score)
                existing.vector_score += result.vector_score
                existing.keyword_score = max(existing.keyword_score, result.keyword_score)  
                existing.graph_score += result.graph_score
                
                # Merge match reasons
                if existing.match_reasons and result.match_reasons:
                    existing.match_reasons.extend(result.match_reasons)
                    existing.match_reasons = list(set(existing.match_reasons))  # Remove duplicates
                
            else:
                result_map[result.doc_id] = result
        
        return list(result_map.values())
    
    def _calculate_precedence_score(self, result: HybridSearchResult) -> float:
        """Calculate legal precedence boost based on authority hierarchy."""
        
        # Higher precedence documents get higher scores
        authority_level = result.legal_authority_level
        base_precedence = (6 - authority_level) * 0.2  # 1.0 for constitution, 0.2 for jury instructions
        
        # Additional boosts for specific document characteristics
        precedence_boost = 0.0
        
        # Boost for documents with many cross-references (more connected = more important)
        cross_ref_count = len(result.cross_references or [])
        precedence_boost += min(cross_ref_count * 0.1, 0.5)
        
        # Boost for recent or frequently cited documents (if metadata available)
        metadata = result.metadata or {}
        if metadata.get('effective_date'):
            # More recent rules/statutes get slight boost
            precedence_boost += 0.1
        
        return base_precedence + precedence_boost
    
    def _generate_match_explanation(self, query: str, query_analysis: Dict, 
                                  result: HybridSearchResult) -> List[str]:
        """Generate human-readable explanation of why document matched."""
        
        explanations = []
        
        # Add existing match reasons
        if result.match_reasons:
            explanations.extend(result.match_reasons)
        
        # Add score component explanations
        if result.vector_score > 0:
            explanations.append(f"Semantic similarity: {result.vector_score:.2f}")
        
        if result.keyword_score > 0:
            explanations.append(f"Keyword relevance: {result.keyword_score:.2f}")
        
        if result.graph_score > 0:
            explanations.append(f"Related document score: {result.graph_score:.2f}")
        
        if result.precedence_score > 0:
            explanations.append(f"Legal authority boost: {result.precedence_score:.2f}")
        
        # Add document type context
        doc_type_names = {
            "statute": "Florida Statute",
            "criminal_rule": "Criminal Procedure Rule",
            "jury_instruction": "Jury Instruction", 
            "opinion": "Court Opinion"
        }
        
        doc_type_name = doc_type_names.get(result.doc_type, result.doc_type)
        explanations.append(f"Document type: {doc_type_name}")
        
        return explanations
    
    def explain_search(self, query: str, max_results: int = 5) -> Dict[str, Any]:
        """Provide detailed explanation of search process and results."""
        
        # Perform search
        results = self.search(query, max_results)
        
        # Generate explanation
        query_analysis = self._analyze_query(query)
        
        explanation = {
            "query": query,
            "query_analysis": query_analysis,
            "search_strategy": {
                "methods_used": ["keyword", "graph"],
                "authority_weighting": True,
                "total_candidates": len(results)
            },
            "results": [
                {
                    "rank": i + 1,
                    "document": {
                        "id": result.doc_id,
                        "type": result.doc_type,
                        "title": result.title[:100] + "..." if len(result.title) > 100 else result.title
                    },
                    "scores": {
                        "total": result.total_score,
                        "keyword": result.keyword_score,
                        "graph": result.graph_score,
                        "precedence": result.precedence_score,
                        "authority_level": result.legal_authority_level
                    },
                    "match_explanation": result.match_reasons
                }
                for i, result in enumerate(results)
            ],
            "search_performance": {
                "total_documents_searched": sum(len(docs) for docs in self.rag_system.documents.values()),
                "search_methods_available": ["keyword", "graph", "vector (when libraries installed)"],
                "knowledge_graph_relationships": len(self.knowledge_graph.relationships)
            }
        }
        
        return explanation


def main():
    """Demo the hybrid legal search engine."""
    print("🔍 Hybrid Legal Search Engine")
    print("=" * 50)
    
    # Initialize search engine
    search_engine = HybridLegalSearchEngine()
    
    # Demo queries
    demo_queries = [
        "Rule 3.190 pretrial motions",
        "Miranda rights and custody",
        "jury instruction reasonable doubt",
        "search warrant probable cause",
        "motion to suppress evidence"
    ]
    
    for query in demo_queries:
        print(f"\n📋 Query: '{query}'")
        print("-" * 40)
        
        # Perform search
        results = search_engine.search(query, max_results=3)
        
        for i, result in enumerate(results, 1):
            print(f"{i}. [{result.doc_type}] {result.title}")
            print(f"   Total Score: {result.total_score:.2f}")
            print(f"   Components: Keyword={result.keyword_score:.2f}, Graph={result.graph_score:.2f}, Authority={result.precedence_score:.2f}")
            print(f"   Authority Level: {result.legal_authority_level}/5")
            if result.match_reasons:
                print(f"   Why: {'; '.join(result.match_reasons[:2])}")
            print()
    
    # Demo search explanation
    print(f"\n🔍 Detailed Search Explanation:")
    print("-" * 40)
    
    explanation = search_engine.explain_search("motion to suppress evidence", max_results=2)
    print(f"Query: {explanation['query']}")
    print(f"Query type: {explanation['query_analysis']['query_type']}")
    print(f"Key terms: {', '.join(explanation['query_analysis']['key_terms'])}")
    print(f"Search methods: {', '.join(explanation['search_strategy']['methods_used'])}")
    
    print(f"\nTop Results:")
    for result in explanation['results']:
        print(f"  {result['rank']}. {result['document']['title']}")
        print(f"     Score breakdown: {result['scores']}")
        print(f"     Match reasons: {'; '.join(result['match_explanation'][:2])}")
    
    print(f"\n✅ Hybrid search demonstration complete!")


if __name__ == "__main__":
    main()