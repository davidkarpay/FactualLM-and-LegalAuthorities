#!/usr/bin/env python3

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, asdict
from pathlib import Path
import numpy as np
import networkx as nx
from sklearn.cluster import KMeans, DBSCAN
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.feature_extraction.text import TfidfVectorizer
import spacy
from transformers import AutoTokenizer, AutoModel, pipeline
import torch
import sqlite3
from sentence_transformers import SentenceTransformer
import pickle
import re
from crewai import Agent, Task, Crew
from langchain_core.tools import Tool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class LegalConcept:
    concept_id: str
    name: str
    definition: str
    category: str
    related_concepts: List[str]
    precedent_strength: float
    usage_frequency: int
    semantic_embedding: np.ndarray

@dataclass
class CitationNetwork:
    document_id: str
    title: str
    citations_in: List[str]
    citations_out: List[str]
    authority_score: float
    influence_score: float
    network_centrality: float
    temporal_relevance: float

@dataclass
class LegalReasoningPath:
    query: str
    reasoning_steps: List[Dict[str, Any]]
    supporting_authorities: List[str]
    confidence_score: float
    legal_principles: List[str]
    potential_counterarguments: List[str]

class SemanticClusteringEngine:
    def __init__(self, embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.embedding_model = SentenceTransformer(embedding_model)
        self.legal_clusters = {}
        self.concept_embeddings = {}
        self.nlp = spacy.load("en_core_web_sm")
        
        self.legal_categories = {
            'constitutional': ['due process', 'equal protection', 'first amendment', 'fourth amendment'],
            'contract': ['offer', 'acceptance', 'consideration', 'breach', 'damages'],
            'tort': ['negligence', 'duty', 'causation', 'liability', 'damages'],
            'criminal': ['mens rea', 'actus reus', 'intent', 'defense', 'punishment'],
            'property': ['ownership', 'title', 'possession', 'easement', 'zoning'],
            'procedure': ['jurisdiction', 'venue', 'discovery', 'motion', 'appeal']
        }

    async def cluster_legal_concepts(self, documents: List[Dict[str, Any]]) -> Dict[str, List[LegalConcept]]:
        all_concepts = []
        
        for doc in documents:
            concepts = await self._extract_legal_concepts(doc)
            all_concepts.extend(concepts)
        
        if not all_concepts:
            return {}
        
        embeddings = np.array([concept.semantic_embedding for concept in all_concepts])
        
        optimal_clusters = self._determine_optimal_clusters(embeddings)
        kmeans = KMeans(n_clusters=optimal_clusters, random_state=42)
        cluster_labels = kmeans.fit_predict(embeddings)
        
        clustered_concepts = {}
        for i, concept in enumerate(all_concepts):
            cluster_id = f"cluster_{cluster_labels[i]}"
            if cluster_id not in clustered_concepts:
                clustered_concepts[cluster_id] = []
            clustered_concepts[cluster_id].append(concept)
        
        return clustered_concepts

    async def _extract_legal_concepts(self, document: Dict[str, Any]) -> List[LegalConcept]:
        text = f"{document.get('title', '')} {document.get('content', '')}"
        doc = self.nlp(text)
        
        concepts = []
        concept_texts = []
        
        for category, terms in self.legal_categories.items():
            for term in terms:
                if term.lower() in text.lower():
                    concept_texts.append(term)
        
        for ent in doc.ents:
            if ent.label_ in ['LAW', 'ORG'] and len(ent.text) > 3:
                concept_texts.append(ent.text)
        
        for noun_phrase in doc.noun_chunks:
            if len(noun_phrase.text.split()) > 1 and len(noun_phrase.text) < 50:
                concept_texts.append(noun_phrase.text)
        
        if concept_texts:
            embeddings = self.embedding_model.encode(concept_texts)
            
            for i, concept_text in enumerate(concept_texts):
                category = self._categorize_concept(concept_text)
                
                concept = LegalConcept(
                    concept_id=f"{document.get('document_id', 'unknown')}_{i}",
                    name=concept_text,
                    definition=self._generate_concept_definition(concept_text),
                    category=category,
                    related_concepts=self._find_related_concepts(concept_text, concept_texts),
                    precedent_strength=self._calculate_precedent_strength(concept_text, document),
                    usage_frequency=text.lower().count(concept_text.lower()),
                    semantic_embedding=embeddings[i]
                )
                concepts.append(concept)
        
        return concepts

    def _determine_optimal_clusters(self, embeddings: np.ndarray) -> int:
        if len(embeddings) < 10:
            return min(3, len(embeddings))
        
        max_clusters = min(20, len(embeddings) // 3)
        inertias = []
        
        for k in range(2, max_clusters + 1):
            kmeans = KMeans(n_clusters=k, random_state=42)
            kmeans.fit(embeddings)
            inertias.append(kmeans.inertia_)
        
        deltas = np.diff(inertias)
        second_deltas = np.diff(deltas)
        
        if len(second_deltas) > 0:
            optimal_k = np.argmax(second_deltas) + 3
            return min(optimal_k, max_clusters)
        
        return max_clusters // 2

    def _categorize_concept(self, concept_text: str) -> str:
        concept_lower = concept_text.lower()
        
        for category, terms in self.legal_categories.items():
            if any(term in concept_lower for term in terms):
                return category
        
        return 'general'

    def _generate_concept_definition(self, concept_text: str) -> str:
        return f"Legal concept: {concept_text}"

    def _find_related_concepts(self, target_concept: str, all_concepts: List[str]) -> List[str]:
        target_embedding = self.embedding_model.encode([target_concept])
        other_embeddings = self.embedding_model.encode([c for c in all_concepts if c != target_concept])
        
        if len(other_embeddings) == 0:
            return []
        
        similarities = cosine_similarity(target_embedding, other_embeddings)[0]
        top_indices = np.argsort(similarities)[-3:]
        
        related = [all_concepts[i] for i in top_indices if similarities[i] > 0.7]
        return related

    def _calculate_precedent_strength(self, concept_text: str, document: Dict[str, Any]) -> float:
        authority_type = document.get('authority_type', '').lower()
        
        authority_weights = {
            'supreme_court': 1.0,
            'appellate': 0.8,
            'circuit': 0.6,
            'district': 0.4,
            'administrative': 0.3
        }
        
        base_weight = 0.5
        for auth_type, weight in authority_weights.items():
            if auth_type in authority_type:
                base_weight = weight
                break
        
        citation_count = document.get('metadata', {}).get('citation_count', 0)
        citation_factor = min(citation_count / 100.0, 0.5)
        
        return min(base_weight + citation_factor, 1.0)

class CitationNetworkAnalyzer:
    def __init__(self):
        self.citation_graph = nx.DiGraph()
        self.authority_scores = {}
        
    async def build_citation_network(self, documents: List[Dict[str, Any]]) -> Dict[str, CitationNetwork]:
        self.citation_graph.clear()
        citation_networks = {}
        
        for doc in documents:
            doc_id = doc.get('document_id', '')
            if not doc_id:
                continue
                
            self.citation_graph.add_node(doc_id, **doc)
            
            citations_out = self._extract_citations(doc.get('content', ''))
            citations_in = self._find_citing_documents(doc_id, documents)
            
            for cited_doc in citations_out:
                if cited_doc in [d.get('document_id') for d in documents]:
                    self.citation_graph.add_edge(doc_id, cited_doc)
        
        authority_scores = await self._calculate_authority_scores()
        
        for doc in documents:
            doc_id = doc.get('document_id', '')
            if doc_id in self.citation_graph:
                citations_in = list(self.citation_graph.predecessors(doc_id))
                citations_out = list(self.citation_graph.successors(doc_id))
                
                network = CitationNetwork(
                    document_id=doc_id,
                    title=doc.get('title', ''),
                    citations_in=citations_in,
                    citations_out=citations_out,
                    authority_score=authority_scores.get(doc_id, 0.0),
                    influence_score=self._calculate_influence_score(doc_id),
                    network_centrality=self._calculate_centrality(doc_id),
                    temporal_relevance=self._calculate_temporal_relevance(doc)
                )
                
                citation_networks[doc_id] = network
        
        return citation_networks

    def _extract_citations(self, content: str) -> List[str]:
        citation_patterns = [
            r'\b\d+\s+So\.\s*(?:2d|3d)?\s*\d+\b',
            r'\b\d+\s+F\.\s*(?:2d|3d)?\s*\d+\b',
            r'\b\d+\s+U\.S\.\s*\d+\b',
            r'\bFla\.\s*Stat\.\s*§?\s*\d+(?:\.\d+)*\b'
        ]
        
        citations = []
        for pattern in citation_patterns:
            matches = re.finditer(pattern, content, re.IGNORECASE)
            citations.extend([match.group().strip() for match in matches])
        
        return list(set(citations))

    def _find_citing_documents(self, target_doc_id: str, documents: List[Dict[str, Any]]) -> List[str]:
        citing_docs = []
        
        for doc in documents:
            if doc.get('document_id') == target_doc_id:
                continue
            
            content = doc.get('content', '')
            if target_doc_id in content or doc.get('title', '') in content:
                citing_docs.append(doc.get('document_id', ''))
        
        return citing_docs

    async def _calculate_authority_scores(self) -> Dict[str, float]:
        if not self.citation_graph.nodes():
            return {}
        
        try:
            pagerank_scores = nx.pagerank(self.citation_graph, alpha=0.85, max_iter=100)
        except:
            pagerank_scores = {node: 1.0 for node in self.citation_graph.nodes()}
        
        in_degree_centrality = nx.in_degree_centrality(self.citation_graph)
        
        authority_scores = {}
        for node in self.citation_graph.nodes():
            pagerank = pagerank_scores.get(node, 0.0)
            in_degree = in_degree_centrality.get(node, 0.0)
            
            authority_scores[node] = (pagerank * 0.7 + in_degree * 0.3)
        
        return authority_scores

    def _calculate_influence_score(self, doc_id: str) -> float:
        if doc_id not in self.citation_graph:
            return 0.0
        
        out_degree = self.citation_graph.out_degree(doc_id)
        descendants = len(nx.descendants(self.citation_graph, doc_id))
        
        return min((out_degree * 0.6 + descendants * 0.4) / 10.0, 1.0)

    def _calculate_centrality(self, doc_id: str) -> float:
        if doc_id not in self.citation_graph or len(self.citation_graph.nodes()) < 2:
            return 0.0
        
        try:
            betweenness = nx.betweenness_centrality(self.citation_graph).get(doc_id, 0.0)
            closeness = nx.closeness_centrality(self.citation_graph).get(doc_id, 0.0)
            return (betweenness * 0.6 + closeness * 0.4)
        except:
            return 0.0

    def _calculate_temporal_relevance(self, document: Dict[str, Any]) -> float:
        metadata = document.get('metadata', {})
        
        if 'date' not in metadata:
            return 0.5
        
        try:
            doc_date = datetime.fromisoformat(metadata['date'])
            current_date = datetime.now()
            
            age_days = (current_date - doc_date).days
            
            if age_days <= 365:
                return 1.0
            elif age_days <= 365 * 5:
                return 0.8
            elif age_days <= 365 * 10:
                return 0.6
            elif age_days <= 365 * 20:
                return 0.4
            else:
                return 0.2
                
        except:
            return 0.5

class LegalReasoningEngine:
    def __init__(self):
        self.reasoning_pipeline = pipeline(
            "text-generation", 
            model="microsoft/DialoGPT-medium",
            tokenizer="microsoft/DialoGPT-medium"
        )
        self.legal_principles = self._load_legal_principles()
        
    def _load_legal_principles(self) -> Dict[str, List[str]]:
        return {
            'constitutional': [
                'Due process requires fair procedures',
                'Equal protection prohibits arbitrary discrimination',
                'First Amendment protects free speech with limited exceptions'
            ],
            'contract': [
                'Contracts require offer, acceptance, and consideration',
                'Material breach excuses performance by the other party',
                'Impossibility of performance can discharge contractual duties'
            ],
            'tort': [
                'Negligence requires duty, breach, causation, and damages',
                'Strict liability applies to abnormally dangerous activities',
                'Assumption of risk can bar recovery in negligence'
            ],
            'criminal': [
                'Guilt must be proven beyond a reasonable doubt',
                'Mens rea and actus reus are required for most crimes',
                'Constitutional rights must be protected in criminal proceedings'
            ]
        }

    async def generate_legal_reasoning(self, query: str, supporting_docs: List[Dict[str, Any]]) -> LegalReasoningPath:
        reasoning_steps = []
        
        step1 = await self._identify_legal_issues(query)
        reasoning_steps.append({
            'step': 1,
            'description': 'Legal Issue Identification',
            'content': step1,
            'type': 'analysis'
        })
        
        step2 = await self._find_applicable_law(query, supporting_docs)
        reasoning_steps.append({
            'step': 2,
            'description': 'Applicable Law',
            'content': step2,
            'type': 'authority'
        })
        
        step3 = await self._apply_law_to_facts(query, step2['authorities'])
        reasoning_steps.append({
            'step': 3,
            'description': 'Legal Analysis',
            'content': step3,
            'type': 'application'
        })
        
        step4 = await self._identify_counterarguments(query, step2['authorities'])
        reasoning_steps.append({
            'step': 4,
            'description': 'Potential Counterarguments',
            'content': step4,
            'type': 'counteranalysis'
        })
        
        confidence_score = self._calculate_reasoning_confidence(reasoning_steps, supporting_docs)
        
        return LegalReasoningPath(
            query=query,
            reasoning_steps=reasoning_steps,
            supporting_authorities=[doc.get('document_id', '') for doc in supporting_docs[:5]],
            confidence_score=confidence_score,
            legal_principles=step2.get('principles', []),
            potential_counterarguments=step4.get('arguments', [])
        )

    async def _identify_legal_issues(self, query: str) -> Dict[str, Any]:
        legal_issue_patterns = {
            'constitutional': r'\b(?:constitutional|amendment|due process|equal protection|first amendment)\b',
            'contract': r'\b(?:contract|agreement|breach|consideration|performance)\b',
            'tort': r'\b(?:negligence|liability|damages|duty|causation)\b',
            'criminal': r'\b(?:criminal|crime|intent|mens rea|actus reus|defense)\b',
            'procedure': r'\b(?:procedure|jurisdiction|venue|discovery|motion|appeal)\b'
        }
        
        identified_issues = []
        query_lower = query.lower()
        
        for issue_type, pattern in legal_issue_patterns.items():
            if re.search(pattern, query_lower):
                identified_issues.append(issue_type)
        
        return {
            'issues': identified_issues,
            'primary_issue': identified_issues[0] if identified_issues else 'general',
            'complexity': len(identified_issues)
        }

    async def _find_applicable_law(self, query: str, supporting_docs: List[Dict[str, Any]]) -> Dict[str, Any]:
        authorities = []
        principles = []
        
        for doc in supporting_docs[:10]:
            authority_type = doc.get('authority_type', '').lower()
            relevance_score = self._calculate_doc_relevance(query, doc)
            
            if relevance_score > 0.3:
                authorities.append({
                    'document_id': doc.get('document_id'),
                    'title': doc.get('title'),
                    'type': authority_type,
                    'relevance': relevance_score,
                    'citation': doc.get('metadata', {}).get('citation', '')
                })
        
        primary_issue = await self._identify_legal_issues(query)
        issue_type = primary_issue.get('primary_issue', 'general')
        
        if issue_type in self.legal_principles:
            principles = self.legal_principles[issue_type]
        
        return {
            'authorities': sorted(authorities, key=lambda x: x['relevance'], reverse=True),
            'principles': principles,
            'hierarchy': self._establish_authority_hierarchy(authorities)
        }

    def _calculate_doc_relevance(self, query: str, document: Dict[str, Any]) -> float:
        doc_text = f"{document.get('title', '')} {document.get('content', '')[:1000]}"
        query_terms = query.lower().split()
        doc_text_lower = doc_text.lower()
        
        term_matches = sum(1 for term in query_terms if term in doc_text_lower)
        term_coverage = term_matches / len(query_terms) if query_terms else 0
        
        authority_weight = document.get('metadata', {}).get('authority_weight', 0.5)
        
        return (term_coverage * 0.7 + authority_weight * 0.3)

    def _establish_authority_hierarchy(self, authorities: List[Dict[str, Any]]) -> List[str]:
        hierarchy_order = [
            'florida_supreme_court',
            'florida_constitution', 
            'florida_statutes',
            'district_court',
            'appellate_court',
            'circuit_court'
        ]
        
        sorted_authorities = []
        for level in hierarchy_order:
            matching_authorities = [
                auth for auth in authorities 
                if level in auth.get('type', '').lower()
            ]
            sorted_authorities.extend(matching_authorities)
        
        return [auth['document_id'] for auth in sorted_authorities]

    async def _apply_law_to_facts(self, query: str, authorities: List[Dict[str, Any]]) -> Dict[str, Any]:
        analysis_points = []
        
        for authority in authorities[:5]:
            point = f"Under {authority['title']}, the analysis considers {query}"
            analysis_points.append({
                'authority': authority['document_id'],
                'analysis': point,
                'strength': authority['relevance']
            })
        
        return {
            'analysis_points': analysis_points,
            'conclusion': f"Based on the applicable authorities, {query} involves consideration of multiple legal factors.",
            'strength_assessment': 'moderate'
        }

    async def _identify_counterarguments(self, query: str, authorities: List[Dict[str, Any]]) -> Dict[str, Any]:
        counterarguments = [
            "Alternative interpretation of the applicable statute",
            "Different precedential authority may apply",
            "Factual distinctions may limit precedential value",
            "Recent legal developments may affect analysis"
        ]
        
        return {
            'arguments': counterarguments[:3],
            'strength': 'moderate',
            'requires_further_research': True
        }

    def _calculate_reasoning_confidence(self, reasoning_steps: List[Dict[str, Any]], supporting_docs: List[Dict[str, Any]]) -> float:
        base_confidence = 0.5
        
        if len(supporting_docs) >= 5:
            base_confidence += 0.2
        
        if len(reasoning_steps) >= 4:
            base_confidence += 0.1
        
        authority_quality = sum(
            doc.get('metadata', {}).get('authority_weight', 0.5) 
            for doc in supporting_docs[:5]
        ) / min(5, len(supporting_docs))
        
        base_confidence += authority_quality * 0.2
        
        return min(base_confidence, 1.0)

class LegalAIEnhancementSpecialist:
    def __init__(self, data_path: str = "/Users/davidluciankarpay/Projects/FactualLM-and-LegalAuthorities/data"):
        self.data_path = Path(data_path)
        self.clustering_engine = SemanticClusteringEngine()
        self.citation_analyzer = CitationNetworkAnalyzer()
        self.reasoning_engine = LegalReasoningEngine()
        
        self.agent = Agent(
            role='Legal AI Enhancement Specialist',
            goal='Develop semantic clustering, citation networks, and legal reasoning capabilities',
            backstory="""You are an expert in legal AI, knowledge representation, and advanced analytics.
            Your expertise includes semantic analysis, citation networks, legal reasoning, and AI-enhanced
            legal research. You understand how to extract insights from legal document relationships.""",
            verbose=True,
            allow_delegation=False,
            tools=self._create_tools()
        )

    def _create_tools(self) -> List[Tool]:
        tools = []
        
        async def perform_semantic_clustering(documents_json: str) -> str:
            try:
                documents = json.loads(documents_json)
                clusters = await self.clustering_engine.cluster_legal_concepts(documents)
                
                result = {}
                for cluster_id, concepts in clusters.items():
                    result[cluster_id] = [
                        {
                            'name': concept.name,
                            'category': concept.category,
                            'precedent_strength': concept.precedent_strength
                        } for concept in concepts
                    ]
                
                return json.dumps(result, indent=2)
            except Exception as e:
                return f"Clustering failed: {str(e)}"
        
        async def analyze_citation_network(documents_json: str) -> str:
            try:
                documents = json.loads(documents_json)
                networks = await self.citation_analyzer.build_citation_network(documents)
                
                result = {}
                for doc_id, network in networks.items():
                    result[doc_id] = {
                        'authority_score': network.authority_score,
                        'influence_score': network.influence_score,
                        'centrality': network.network_centrality,
                        'citations_in_count': len(network.citations_in),
                        'citations_out_count': len(network.citations_out)
                    }
                
                return json.dumps(result, indent=2)
            except Exception as e:
                return f"Citation analysis failed: {str(e)}"
        
        async def generate_legal_reasoning(query: str, documents_json: str) -> str:
            try:
                documents = json.loads(documents_json)
                reasoning = await self.reasoning_engine.generate_legal_reasoning(query, documents)
                return json.dumps(asdict(reasoning), indent=2, default=str)
            except Exception as e:
                return f"Legal reasoning failed: {str(e)}"
        
        tools.extend([
            Tool(
                name="perform_semantic_clustering",
                description="Perform semantic clustering of legal concepts from documents",
                func=lambda docs: asyncio.run(perform_semantic_clustering(docs))
            ),
            Tool(
                name="analyze_citation_network", 
                description="Analyze citation networks and authority relationships",
                func=lambda docs: asyncio.run(analyze_citation_network(docs))
            ),
            Tool(
                name="generate_legal_reasoning",
                description="Generate legal reasoning paths for queries",
                func=lambda query, docs: asyncio.run(generate_legal_reasoning(query, docs))
            )
        ])
        
        return tools

    async def enhance_legal_ai_capabilities(self) -> Dict[str, Any]:
        tasks = [
            Task(
                description="Implement semantic clustering engine for legal concepts with Florida law specialization",
                agent=self.agent,
                expected_output="Semantic clustering system with legal concept categorization and relationship mapping"
            ),
            Task(
                description="Build citation network analyzer with authority scoring and influence metrics",
                agent=self.agent,
                expected_output="Citation network system with PageRank authority scoring and centrality analysis"
            ),
            Task(
                description="Create legal reasoning engine with multi-step analysis and counterargument identification",
                agent=self.agent,
                expected_output="Legal reasoning system with structured analysis paths and confidence scoring"
            ),
            Task(
                description="Integrate AI enhancements with vector search and content processing systems",
                agent=self.agent,
                expected_output="Integrated AI enhancement suite with cross-system compatibility"
            )
        ]
        
        crew = Crew(
            agents=[self.agent],
            tasks=tasks,
            verbose=True
        )
        
        result = crew.kickoff()
        
        return {
            'status': 'enhanced',
            'clustering_engine': 'Semantic clustering with legal concept categorization',
            'citation_analyzer': 'Network analysis with authority scoring and influence metrics',
            'reasoning_engine': 'Multi-step legal reasoning with confidence assessment',
            'ai_features': [
                'Semantic concept clustering with legal domain specialization',
                'Citation network analysis with PageRank authority scoring',
                'Multi-step legal reasoning with structured analysis paths',
                'Counterargument identification and confidence scoring',
                'Legal principle application and hierarchy establishment',
                'Temporal relevance analysis for authority assessment'
            ],
            'crew_result': str(result)
        }

    def get_status(self) -> Dict[str, Any]:
        return {
            'specialist': 'Legal AI Enhancement Specialist',
            'status': 'active',
            'enhancement_status': 'operational',
            'capabilities': [
                'Semantic concept clustering and categorization',
                'Citation network analysis with authority metrics',
                'Legal reasoning with structured analysis paths',
                'AI-enhanced legal research and insights',
                'Cross-system integration and compatibility'
            ]
        }

if __name__ == "__main__":
    specialist = LegalAIEnhancementSpecialist()
    
    async def test_enhancements():
        sample_docs = [
            {
                'document_id': 'doc1',
                'title': 'Florida Contract Law Precedent',
                'content': 'Contract formation requires offer, acceptance, and consideration...',
                'authority_type': 'florida_supreme_court',
                'metadata': {'authority_weight': 0.9, 'citation_count': 150}
            },
            {
                'document_id': 'doc2', 
                'title': 'Due Process Constitutional Analysis',
                'content': 'Due process requires fair procedures and notice...',
                'authority_type': 'constitutional',
                'metadata': {'authority_weight': 1.0, 'citation_count': 200}
            }
        ]
        
        print("Testing Legal AI Enhancement Specialist...")
        
        print("\n1. Testing semantic clustering...")
        clusters = await specialist.clustering_engine.cluster_legal_concepts(sample_docs)
        for cluster_id, concepts in clusters.items():
            print(f"  {cluster_id}: {len(concepts)} concepts")
            
        print("\n2. Testing citation network analysis...")
        networks = await specialist.citation_analyzer.build_citation_network(sample_docs)
        for doc_id, network in networks.items():
            print(f"  {doc_id}: Authority={network.authority_score:.3f}, Influence={network.influence_score:.3f}")
            
        print("\n3. Testing legal reasoning...")
        reasoning = await specialist.reasoning_engine.generate_legal_reasoning(
            "What are the requirements for contract formation?", 
            sample_docs
        )
        print(f"  Reasoning steps: {len(reasoning.reasoning_steps)}")
        print(f"  Confidence: {reasoning.confidence_score:.3f}")
    
    asyncio.run(test_enhancements())