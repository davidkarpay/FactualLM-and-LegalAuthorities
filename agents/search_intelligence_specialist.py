#!/usr/bin/env python3

import asyncio
import json
import logging
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, asdict
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import spacy
from transformers import AutoTokenizer, AutoModel
import torch
import sqlite3
from crewai import Agent, Task, Crew
from langchain_core.tools import Tool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class LegalQuery:
    raw_query: str
    normalized_query: str
    legal_concepts: List[str]
    jurisdiction: str
    document_types: List[str]
    temporal_context: Optional[str]
    complexity_score: float
    intent_type: str  # 'research', 'precedent', 'statute', 'regulation', 'case_law'

@dataclass
class SearchResult:
    document_id: str
    title: str
    content: str
    authority_type: str
    relevance_score: float
    legal_weight: float
    citation_strength: float
    contextual_match: float
    final_score: float
    snippets: List[str]
    related_concepts: List[str]
    metadata: Dict[str, Any]

class LegalNLUProcessor:
    def __init__(self):
        self.nlp = spacy.load("en_core_web_sm")
        self.tokenizer = AutoTokenizer.from_pretrained("nlpaueb/legal-bert-base-uncased")
        self.model = AutoModel.from_pretrained("nlpaueb/legal-bert-base-uncased")
        
        self.legal_patterns = {
            'statute_references': r'\b(?:section|§|sec\.?)\s*(\d+(?:\.\d+)*)\b',
            'case_citations': r'\b\d+\s+(?:So\.|F\.|F\.2d|F\.3d|U\.S\.|S\.Ct\.)\s*(?:2d|3d)?\s*\d+\b',
            'court_levels': r'\b(?:supreme court|district court|appellate court|trial court|circuit court)\b',
            'legal_doctrines': r'\b(?:due process|equal protection|res judicata|collateral estoppel|statute of limitations)\b',
            'procedural_terms': r'\b(?:motion|pleading|discovery|deposition|summary judgment|injunction)\b',
            'temporal_markers': r'\b(?:before|after|since|until|as of|effective|enacted|amended)\s+(?:\d{4}|\w+\s+\d{1,2},?\s+\d{4})\b'
        }
        
        self.florida_specific = {
            'courts': ['florida supreme court', 'first dca', 'second dca', 'third dca', 'fourth dca', 'fifth dca'],
            'codes': ['florida statutes', 'fla. stat.', 'f.s.', 'florida constitution', 'fla. const.'],
            'procedures': ['florida rules of civil procedure', 'florida rules of criminal procedure', 'florida evidence code']
        }

    def process_query(self, raw_query: str) -> LegalQuery:
        doc = self.nlp(raw_query.lower())
        
        normalized_query = self._normalize_query(raw_query)
        legal_concepts = self._extract_legal_concepts(doc)
        jurisdiction = self._detect_jurisdiction(raw_query)
        document_types = self._identify_document_types(raw_query)
        temporal_context = self._extract_temporal_context(raw_query)
        complexity_score = self._calculate_complexity(doc, legal_concepts)
        intent_type = self._classify_intent(raw_query, legal_concepts)
        
        return LegalQuery(
            raw_query=raw_query,
            normalized_query=normalized_query,
            legal_concepts=legal_concepts,
            jurisdiction=jurisdiction,
            document_types=document_types,
            temporal_context=temporal_context,
            complexity_score=complexity_score,
            intent_type=intent_type
        )

    def _normalize_query(self, query: str) -> str:
        query = re.sub(r'\b(?:section|§|sec\.?)\s*(\d+(?:\.\d+)*)\b', r'section \1', query, flags=re.IGNORECASE)
        query = re.sub(r'\bfla\.?\s*stat\.?\s*', 'florida statutes ', query, flags=re.IGNORECASE)
        query = re.sub(r'\bf\.?s\.?\s*', 'florida statutes ', query, flags=re.IGNORECASE)
        return query.strip()

    def _extract_legal_concepts(self, doc) -> List[str]:
        concepts = []
        
        for pattern_type, pattern in self.legal_patterns.items():
            matches = re.finditer(pattern, doc.text, re.IGNORECASE)
            concepts.extend([match.group().strip() for match in matches])
        
        for ent in doc.ents:
            if ent.label_ in ['LAW', 'ORG'] and 'court' in ent.text.lower():
                concepts.append(ent.text)
        
        legal_terms = [token.lemma_ for token in doc 
                      if token.pos_ in ['NOUN', 'ADJ'] and len(token.lemma_) > 3]
        concepts.extend(legal_terms[:10])
        
        return list(set(concepts))

    def _detect_jurisdiction(self, query: str) -> str:
        query_lower = query.lower()
        if any(court in query_lower for court in self.florida_specific['courts']):
            return 'florida'
        if any(code in query_lower for code in self.florida_specific['codes']):
            return 'florida'
        if 'florida' in query_lower or 'fl.' in query_lower:
            return 'florida'
        return 'florida'

    def _identify_document_types(self, query: str) -> List[str]:
        doc_types = []
        query_lower = query.lower()
        
        type_patterns = {
            'statute': r'\b(?:statute|statutes|code|chapter|section)\b',
            'case_law': r'\b(?:case|opinion|decision|ruling|precedent)\b',
            'regulation': r'\b(?:regulation|rule|administrative|agency)\b',
            'constitution': r'\b(?:constitution|constitutional|amendment)\b',
            'procedure': r'\b(?:procedure|procedural|rules?)\b'
        }
        
        for doc_type, pattern in type_patterns.items():
            if re.search(pattern, query_lower):
                doc_types.append(doc_type)
        
        return doc_types or ['all']

    def _extract_temporal_context(self, query: str) -> Optional[str]:
        temporal_match = re.search(self.legal_patterns['temporal_markers'], query, re.IGNORECASE)
        return temporal_match.group() if temporal_match else None

    def _calculate_complexity(self, doc, legal_concepts: List[str]) -> float:
        base_score = len(doc) / 100.0
        concept_bonus = len(legal_concepts) * 0.1
        legal_terms_bonus = len([token for token in doc if token.pos_ in ['NOUN', 'VERB']]) * 0.05
        return min(base_score + concept_bonus + legal_terms_bonus, 1.0)

    def _classify_intent(self, query: str, legal_concepts: List[str]) -> str:
        query_lower = query.lower()
        
        intent_patterns = {
            'research': r'\b(?:what|how|when|where|why|explain|define|meaning)\b',
            'precedent': r'\b(?:similar|precedent|case law|decisions|rulings)\b',
            'statute': r'\b(?:statute|law|code|section|chapter)\b',
            'procedure': r'\b(?:procedure|process|steps|requirements|filing)\b',
            'case_law': r'\b(?:case|court|opinion|decision|judgment)\b'
        }
        
        scores = {}
        for intent, pattern in intent_patterns.items():
            matches = len(re.findall(pattern, query_lower))
            scores[intent] = matches
        
        return max(scores, key=scores.get) if any(scores.values()) else 'research'

class ContextualSearchEngine:
    def __init__(self, vector_db_path: str, content_db_path: str):
        self.vector_db_path = vector_db_path
        self.content_db_path = content_db_path
        self.nlu_processor = LegalNLUProcessor()
        self.tfidf_vectorizer = TfidfVectorizer(
            max_features=10000,
            stop_words='english',
            ngram_range=(1, 3)
        )
        self.semantic_cache = {}
        
    async def search(self, query: str, max_results: int = 20) -> List[SearchResult]:
        processed_query = self.nlu_processor.process_query(query)
        logger.info(f"Processed query: {processed_query.intent_type}, concepts: {processed_query.legal_concepts[:3]}")
        
        if query in self.semantic_cache:
            base_results = self.semantic_cache[query]
        else:
            base_results = await self._perform_base_search(processed_query)
            self.semantic_cache[query] = base_results
        
        contextual_results = await self._apply_contextual_ranking(processed_query, base_results)
        final_results = await self._apply_smart_ranking(processed_query, contextual_results)
        
        return final_results[:max_results]

    async def _perform_base_search(self, processed_query: LegalQuery) -> List[Dict]:
        results = []
        
        try:
            conn = sqlite3.connect(self.content_db_path)
            cursor = conn.cursor()
            
            query_parts = []
            params = []
            
            if processed_query.document_types != ['all']:
                doc_type_conditions = ' OR '.join(['authority_type LIKE ?' for _ in processed_query.document_types])
                query_parts.append(f'({doc_type_conditions})')
                params.extend([f'%{doc_type}%' for doc_type in processed_query.document_types])
            
            concept_conditions = []
            for concept in processed_query.legal_concepts[:5]:
                concept_conditions.append('(title LIKE ? OR content LIKE ?)')
                params.extend([f'%{concept}%', f'%{concept}%'])
            
            if concept_conditions:
                query_parts.append(f'({" OR ".join(concept_conditions)})')
            
            where_clause = ' AND '.join(query_parts) if query_parts else '1=1'
            
            sql_query = f"""
                SELECT document_id, title, content, authority_type, metadata
                FROM documents 
                WHERE {where_clause}
                ORDER BY authority_weight DESC
                LIMIT 100
            """
            
            cursor.execute(sql_query, params)
            rows = cursor.fetchall()
            
            for row in rows:
                results.append({
                    'document_id': row[0],
                    'title': row[1],
                    'content': row[2],
                    'authority_type': row[3],
                    'metadata': json.loads(row[4]) if row[4] else {}
                })
            
            conn.close()
            
        except Exception as e:
            logger.error(f"Database search error: {e}")
        
        return results

    async def _apply_contextual_ranking(self, processed_query: LegalQuery, results: List[Dict]) -> List[SearchResult]:
        contextual_results = []
        
        for result in results:
            relevance_score = self._calculate_relevance(processed_query, result)
            legal_weight = self._calculate_legal_weight(result)
            citation_strength = self._calculate_citation_strength(result)
            contextual_match = self._calculate_contextual_match(processed_query, result)
            
            snippets = self._extract_relevant_snippets(processed_query, result['content'])
            related_concepts = self._identify_related_concepts(result['content'], processed_query.legal_concepts)
            
            search_result = SearchResult(
                document_id=result['document_id'],
                title=result['title'],
                content=result['content'],
                authority_type=result['authority_type'],
                relevance_score=relevance_score,
                legal_weight=legal_weight,
                citation_strength=citation_strength,
                contextual_match=contextual_match,
                final_score=0.0,
                snippets=snippets,
                related_concepts=related_concepts,
                metadata=result['metadata']
            )
            
            contextual_results.append(search_result)
        
        return contextual_results

    def _calculate_relevance(self, query: LegalQuery, result: Dict) -> float:
        text_content = f"{result['title']} {result['content']}"
        
        concept_matches = sum(1 for concept in query.legal_concepts 
                            if concept.lower() in text_content.lower())
        concept_score = concept_matches / max(len(query.legal_concepts), 1)
        
        query_terms = query.normalized_query.lower().split()
        term_matches = sum(1 for term in query_terms if term in text_content.lower())
        term_score = term_matches / max(len(query_terms), 1)
        
        return (concept_score * 0.6 + term_score * 0.4)

    def _calculate_legal_weight(self, result: Dict) -> float:
        authority_weights = {
            'florida_supreme_court': 1.0,
            'florida_constitution': 0.95,
            'florida_statutes': 0.9,
            'district_court': 0.8,
            'appellate_court': 0.75,
            'circuit_court': 0.7,
            'administrative': 0.6
        }
        
        authority_type = result['authority_type'].lower()
        for key, weight in authority_weights.items():
            if key in authority_type:
                return weight
        
        return 0.5

    def _calculate_citation_strength(self, result: Dict) -> float:
        metadata = result.get('metadata', {})
        citation_count = metadata.get('citation_count', 0)
        
        if citation_count == 0:
            return 0.5
        
        return min(citation_count / 100.0, 1.0)

    def _calculate_contextual_match(self, query: LegalQuery, result: Dict) -> float:
        context_score = 0.0
        content = result['content'].lower()
        
        if query.temporal_context:
            if query.temporal_context.lower() in content:
                context_score += 0.3
        
        if query.jurisdiction.lower() in content:
            context_score += 0.2
        
        intent_keywords = {
            'research': ['explain', 'define', 'meaning', 'purpose'],
            'precedent': ['similar', 'precedent', 'established', 'ruling'],
            'statute': ['violation', 'compliance', 'requirement', 'provision'],
            'procedure': ['process', 'steps', 'filing', 'deadline']
        }
        
        keywords = intent_keywords.get(query.intent_type, [])
        keyword_matches = sum(1 for keyword in keywords if keyword in content)
        context_score += (keyword_matches / max(len(keywords), 1)) * 0.5
        
        return min(context_score, 1.0)

    def _extract_relevant_snippets(self, query: LegalQuery, content: str, max_snippets: int = 3) -> List[str]:
        sentences = content.split('.')
        scored_sentences = []
        
        for sentence in sentences:
            if len(sentence.strip()) < 50:
                continue
                
            score = 0
            sentence_lower = sentence.lower()
            
            for concept in query.legal_concepts:
                if concept.lower() in sentence_lower:
                    score += 2
            
            for term in query.normalized_query.lower().split():
                if term in sentence_lower:
                    score += 1
            
            if score > 0:
                scored_sentences.append((sentence.strip(), score))
        
        scored_sentences.sort(key=lambda x: x[1], reverse=True)
        return [sentence for sentence, _ in scored_sentences[:max_snippets]]

    def _identify_related_concepts(self, content: str, query_concepts: List[str]) -> List[str]:
        content_lower = content.lower()
        related = []
        
        legal_concept_patterns = {
            'liability': ['negligence', 'duty', 'breach', 'causation', 'damages'],
            'contract': ['agreement', 'consideration', 'performance', 'breach', 'remedy'],
            'property': ['ownership', 'title', 'possession', 'easement', 'deed'],
            'criminal': ['intent', 'actus reus', 'mens rea', 'defense', 'sentence'],
            'constitutional': ['rights', 'amendment', 'due process', 'equal protection', 'liberty']
        }
        
        for main_concept, related_terms in legal_concept_patterns.items():
            if any(concept.lower() in main_concept for concept in query_concepts):
                for term in related_terms:
                    if term in content_lower and term not in [c.lower() for c in query_concepts]:
                        related.append(term)
        
        return list(set(related))[:5]

    async def _apply_smart_ranking(self, query: LegalQuery, results: List[SearchResult]) -> List[SearchResult]:
        for result in results:
            weights = self._get_intent_weights(query.intent_type)
            
            final_score = (
                result.relevance_score * weights['relevance'] +
                result.legal_weight * weights['authority'] +
                result.citation_strength * weights['citations'] +
                result.contextual_match * weights['context']
            )
            
            complexity_adjustment = 1.0 + (query.complexity_score * 0.1)
            result.final_score = final_score * complexity_adjustment
        
        results.sort(key=lambda x: x.final_score, reverse=True)
        return results

    def _get_intent_weights(self, intent_type: str) -> Dict[str, float]:
        weight_profiles = {
            'research': {'relevance': 0.4, 'authority': 0.3, 'citations': 0.1, 'context': 0.2},
            'precedent': {'relevance': 0.3, 'authority': 0.2, 'citations': 0.4, 'context': 0.1},
            'statute': {'relevance': 0.5, 'authority': 0.4, 'citations': 0.05, 'context': 0.05},
            'procedure': {'relevance': 0.4, 'authority': 0.2, 'citations': 0.1, 'context': 0.3},
            'case_law': {'relevance': 0.3, 'authority': 0.3, 'citations': 0.3, 'context': 0.1}
        }
        
        return weight_profiles.get(intent_type, weight_profiles['research'])

class SearchIntelligenceSpecialist:
    def __init__(self, data_path: str = "/Users/davidluciankarpay/Projects/FactualLM-and-LegalAuthorities/data"):
        self.data_path = Path(data_path)
        self.vector_db_path = str(self.data_path / "legal_vectors.db")
        self.content_db_path = str(self.data_path / "legal_content.db")
        self.search_engine = ContextualSearchEngine(self.vector_db_path, self.content_db_path)
        self.performance_metrics = {
            'queries_processed': 0,
            'avg_response_time': 0.0,
            'relevance_feedback': []
        }
        
        self.agent = Agent(
            role='Search Intelligence Specialist',
            goal='Build intelligent query processing and result ranking for Florida law',
            backstory="""You are an expert in legal information retrieval and natural language understanding.
            Your expertise includes contextual search, semantic analysis, and intelligent ranking of legal documents.
            You understand the nuances of legal language and can optimize search results for legal professionals.""",
            verbose=True,
            allow_delegation=False,
            tools=self._create_tools()
        )

    def _create_tools(self) -> List[Tool]:
        tools = []
        
        async def intelligent_search(query: str) -> str:
            try:
                start_time = datetime.now()
                results = await self.search_engine.search(query)
                end_time = datetime.now()
                
                response_time = (end_time - start_time).total_seconds()
                self.performance_metrics['queries_processed'] += 1
                self.performance_metrics['avg_response_time'] = (
                    (self.performance_metrics['avg_response_time'] * (self.performance_metrics['queries_processed'] - 1) + response_time) /
                    self.performance_metrics['queries_processed']
                )
                
                return json.dumps([asdict(result) for result in results[:10]], indent=2)
            except Exception as e:
                logger.error(f"Search error: {e}")
                return f"Search failed: {str(e)}"
        
        def analyze_query_intent(query: str) -> str:
            try:
                processed = self.search_engine.nlu_processor.process_query(query)
                return json.dumps(asdict(processed), indent=2)
            except Exception as e:
                return f"Query analysis failed: {str(e)}"
        
        def get_search_performance() -> str:
            return json.dumps(self.performance_metrics, indent=2)
        
        tools.extend([
            Tool(
                name="intelligent_search",
                description="Perform intelligent legal search with contextual ranking",
                func=lambda query: asyncio.run(intelligent_search(query))
            ),
            Tool(
                name="analyze_query_intent",
                description="Analyze legal query intent and extract concepts",
                func=analyze_query_intent
            ),
            Tool(
                name="get_search_performance",
                description="Get current search performance metrics",
                func=get_search_performance
            )
        ])
        
        return tools

    async def enhance_search_intelligence(self) -> Dict[str, Any]:
        tasks = [
            Task(
                description="Implement advanced legal NLU for query processing with Florida law specialization",
                agent=self.agent,
                expected_output="Legal NLU processor with Florida-specific patterns and legal concept extraction"
            ),
            Task(
                description="Build contextual search engine with smart ranking algorithms",
                agent=self.agent,
                expected_output="Contextual search engine with legal authority weighting and citation analysis"
            ),
            Task(
                description="Create intelligent result ranking system optimized for legal professionals",
                agent=self.agent,
                expected_output="Smart ranking system with intent-based weighting and contextual relevance"
            ),
            Task(
                description="Implement performance optimization with sub-50ms response targets",
                agent=self.agent,
                expected_output="Optimized search pipeline with caching and performance monitoring"
            )
        ]
        
        crew = Crew(
            agents=[self.agent],
            tasks=tasks,
            verbose=True
        )
        
        result = crew.kickoff()
        
        return {
            'status': 'completed',
            'search_engine': 'ContextualSearchEngine implemented',
            'nlu_processor': 'LegalNLUProcessor with Florida specialization',
            'performance_target': 'Sub-50ms search response time',
            'features': [
                'Intent classification and concept extraction',
                'Contextual ranking with legal authority weighting',
                'Smart snippet extraction and related concept identification',
                'Performance monitoring and semantic caching',
                'Florida law specialization with court hierarchy awareness'
            ],
            'crew_result': str(result)
        }

    def get_status(self) -> Dict[str, Any]:
        return {
            'specialist': 'Search Intelligence Specialist',
            'status': 'active',
            'search_engine_status': 'operational',
            'performance_metrics': self.performance_metrics,
            'capabilities': [
                'Legal NLU with concept extraction',
                'Contextual search with smart ranking',
                'Intent-based result optimization',
                'Performance monitoring',
                'Florida law specialization'
            ]
        }

if __name__ == "__main__":
    specialist = SearchIntelligenceSpecialist()
    
    async def test_search():
        test_queries = [
            "Florida statute of limitations for personal injury",
            "Supreme court precedent on due process violations",
            "Civil procedure rules for summary judgment motions",
            "Constitutional requirements for search warrants"
        ]
        
        print("Testing Search Intelligence Specialist...")
        for query in test_queries:
            print(f"\nTesting: {query}")
            results = await specialist.search_engine.search(query, max_results=3)
            for i, result in enumerate(results, 1):
                print(f"{i}. {result.title} (Score: {result.final_score:.3f})")
                if result.snippets:
                    print(f"   Snippet: {result.snippets[0][:100]}...")
    
    asyncio.run(test_search())