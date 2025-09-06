#!/usr/bin/env python3
"""
Cross-System Search and Analysis

This module provides unified search capabilities across both Legal Authorities and FactualLM:
1. Search legal authorities and case facts simultaneously 
2. Cross-reference legal requirements with available facts
3. Identify correlations between legal precedents and case circumstances
4. Provide intelligent recommendations based on law-fact analysis
5. Support complex queries like "Show me similar cases with these facts under this statute"

Key features:
- Unified search interface for legal and factual data
- Intelligent query expansion and legal reasoning
- Fact-to-law and law-to-fact correlation analysis
- Similarity matching for case precedents with factual patterns
"""

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple, Set
from dataclasses import dataclass, asdict
from collections import defaultdict
import re

# Import existing components
from unified_legal_search import ComprehensiveLegalSearchEngine, SearchResult
from legal_rag_interface import LegalRAGInterface
from unified_case_manager import UnifiedCase, UnifiedCaseManager

logger = logging.getLogger(__name__)


@dataclass 
class CrossSystemSearchResult:
    """Result that combines legal authorities with case facts."""
    query: str
    legal_results: List[SearchResult]
    factual_results: List[Dict[str, Any]]
    correlations: List[Dict[str, Any]]
    recommendations: List[str]
    confidence_score: float
    search_timestamp: datetime


@dataclass
class LegalFactCorrelation:
    """Represents a correlation between legal requirement and case fact."""
    legal_element: str
    statute_reference: str
    required_fact_pattern: str
    available_facts: List[str]
    fact_strength: float  # How well facts support legal element
    gaps: List[str]  # Missing facts
    recommendations: List[str]


class CrossSystemSearchEngine:
    """Unified search engine across Legal Authorities and FactualLM systems."""
    
    def __init__(self, legal_data_dir: Path = Path("data"), cases_dir: Path = Path("cases")):
        """Initialize cross-system search engine."""
        self.legal_data_dir = Path(legal_data_dir)
        self.cases_dir = Path(cases_dir)
        
        # Initialize components
        logger.info("Initializing Legal Authorities search...")
        self.legal_search = ComprehensiveLegalSearchEngine()
        self.legal_rag = LegalRAGInterface(legal_data_dir)
        self.case_manager = UnifiedCaseManager(legal_data_dir)
        
        # Initialize fact database connection (would connect to FactualLM DB)
        self.fact_db_path = self.cases_dir / "facts.db"
        self._initialize_fact_database()
        
        # Load legal-factual mapping knowledge
        self._load_correlation_patterns()
        
        logger.info("Cross-system search engine initialized")
    
    def _initialize_fact_database(self):
        """Initialize SQLite database for case facts."""
        self.fact_db_path.parent.mkdir(parents=True, exist_ok=True)
        
        with sqlite3.connect(self.fact_db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS case_facts (
                    id INTEGER PRIMARY KEY,
                    case_number TEXT NOT NULL,
                    fact_type TEXT NOT NULL,  -- witness, evidence, timeline, etc.
                    content TEXT NOT NULL,
                    metadata TEXT,  -- JSON metadata
                    created_date TEXT NOT NULL,
                    FOREIGN KEY (case_number) REFERENCES cases (case_number)
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cases (
                    case_number TEXT PRIMARY KEY,
                    case_name TEXT NOT NULL,
                    charges TEXT NOT NULL,  -- JSON list
                    case_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_date TEXT NOT NULL
                )
            """)
            
            # Create indexes for better search performance
            conn.execute("CREATE INDEX IF NOT EXISTS idx_case_facts_case ON case_facts(case_number)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_case_facts_type ON case_facts(fact_type)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_case_facts_content ON case_facts(content)")
    
    def _load_correlation_patterns(self):
        """Load patterns for correlating legal requirements with facts."""
        # These patterns help identify when facts support or undermine legal elements
        self.correlation_patterns = {
            "search_and_seizure": {
                "legal_keywords": ["warrant", "probable cause", "reasonable suspicion", "search", "seizure"],
                "fact_patterns": [
                    r"officer.*search",
                    r"warrant.*executed",
                    r"consent.*search",
                    r"plain view",
                    r"exigent circumstances"
                ],
                "supporting_facts": [
                    "valid warrant", "written consent", "exigent circumstances",
                    "plain view", "search incident to arrest"
                ],
                "undermining_facts": [
                    "no warrant", "consent withdrawn", "exceeded scope",
                    "unreasonable duration", "lack probable cause"
                ]
            },
            "possession_elements": {
                "legal_keywords": ["possession", "knowledge", "control", "dominion"],
                "fact_patterns": [
                    r"found.*on.*person",
                    r"in.*defendant.*control",
                    r"defendant.*proximity", 
                    r"exclusive.*possession",
                    r"constructive.*possession"
                ],
                "supporting_facts": [
                    "found on person", "exclusive control", "defendant admitted",
                    "only defendant present", "keys in possession"
                ],
                "undermining_facts": [
                    "multiple occupants", "no fingerprints", "denied knowledge",
                    "recent arrival", "belonged to another"
                ]
            },
            "witness_credibility": {
                "legal_keywords": ["credibility", "impeachment", "bias", "reliability"],
                "fact_patterns": [
                    r"witness.*inconsistent",
                    r"prior.*conviction",
                    r"bias.*motive",
                    r"intoxicated.*witness",
                    r"poor.*lighting.*conditions"
                ],
                "supporting_facts": [
                    "consistent statements", "no bias", "good observation",
                    "corroborated testimony", "credible witness"
                ],
                "undermining_facts": [
                    "inconsistent statements", "prior perjury", "financial bias",
                    "poor observation conditions", "intoxication"
                ]
            }
        }
    
    def unified_search(self, query: str, case_number: Optional[str] = None, 
                      include_similar_cases: bool = True, max_results: int = 10) -> CrossSystemSearchResult:
        """Perform unified search across legal authorities and case facts."""
        logger.info(f"Performing unified search for: '{query}'")
        
        # Search legal authorities
        legal_results = self._search_legal_authorities(query, max_results)
        
        # Search case facts
        factual_results = self._search_case_facts(query, case_number, max_results)
        
        # Find correlations between legal and factual results
        correlations = self._find_legal_fact_correlations(legal_results, factual_results, query)
        
        # Generate recommendations
        recommendations = self._generate_search_recommendations(legal_results, factual_results, correlations)
        
        # Calculate confidence score
        confidence_score = self._calculate_confidence_score(legal_results, factual_results, correlations)
        
        # Include similar cases if requested
        if include_similar_cases:
            similar_cases = self._find_similar_cases(query, factual_results)
            factual_results.extend(similar_cases)
        
        return CrossSystemSearchResult(
            query=query,
            legal_results=legal_results[:max_results],
            factual_results=factual_results[:max_results],
            correlations=correlations,
            recommendations=recommendations,
            confidence_score=confidence_score,
            search_timestamp=datetime.now()
        )
    
    def _search_legal_authorities(self, query: str, max_results: int) -> List[SearchResult]:
        """Search legal authorities database."""
        try:
            # Use existing legal search system
            search_results = self.legal_search.search_all_sources(query, max_results)
            
            # Convert to SearchResult objects if needed
            results = []
            for result in search_results.get("results", []):
                search_result = SearchResult(
                    doc_id=result.get("id", ""),
                    doc_type=result.get("type", "legal_authority"),
                    title=result.get("title", ""),
                    content=result.get("content", result.get("text", "")),
                    score=result.get("score", 0.0),
                    metadata=result.get("metadata", {}),
                    snippet=result.get("snippet", result.get("content", "")[:200] + "...")
                )
                results.append(search_result)
            
            return results
            
        except Exception as e:
            logger.error(f"Error searching legal authorities: {e}")
            return []
    
    def _search_case_facts(self, query: str, case_number: Optional[str], max_results: int) -> List[Dict[str, Any]]:
        """Search case facts in FactualLM database."""
        results = []
        
        try:
            with sqlite3.connect(self.fact_db_path) as conn:
                # Build query
                sql_query = """
                    SELECT cf.case_number, cf.fact_type, cf.content, cf.metadata, 
                           cf.created_date, c.case_name, c.charges
                    FROM case_facts cf
                    JOIN cases c ON cf.case_number = c.case_number
                    WHERE cf.content LIKE ?
                """
                
                params = [f"%{query}%"]
                
                if case_number:
                    sql_query += " AND cf.case_number = ?"
                    params.append(case_number)
                
                sql_query += " ORDER BY cf.created_date DESC LIMIT ?"
                params.append(max_results)
                
                cursor = conn.execute(sql_query, params)
                
                for row in cursor.fetchall():
                    result = {
                        "case_number": row[0],
                        "fact_type": row[1],
                        "content": row[2],
                        "metadata": json.loads(row[3]) if row[3] else {},
                        "created_date": row[4],
                        "case_name": row[5],
                        "charges": json.loads(row[6]),
                        "relevance_score": self._calculate_fact_relevance(query, row[2])
                    }
                    results.append(result)
        
        except Exception as e:
            logger.error(f"Error searching case facts: {e}")
        
        return sorted(results, key=lambda x: x["relevance_score"], reverse=True)
    
    def _calculate_fact_relevance(self, query: str, content: str) -> float:
        """Calculate relevance score for fact content."""
        query_terms = set(query.lower().split())
        content_terms = set(content.lower().split())
        
        # Simple term overlap scoring
        overlap = len(query_terms.intersection(content_terms))
        total_terms = len(query_terms)
        
        return overlap / total_terms if total_terms > 0 else 0.0
    
    def _find_legal_fact_correlations(self, legal_results: List[SearchResult], 
                                    factual_results: List[Dict[str, Any]], 
                                    query: str) -> List[Dict[str, Any]]:
        """Find correlations between legal requirements and available facts."""
        correlations = []
        
        # For each legal result, check if we have supporting facts
        for legal_result in legal_results:
            legal_content = legal_result.content.lower()
            
            # Identify which correlation pattern applies
            for pattern_name, pattern_data in self.correlation_patterns.items():
                if any(keyword in legal_content for keyword in pattern_data["legal_keywords"]):
                    
                    # Check factual results for supporting/undermining evidence
                    supporting_facts = []
                    undermining_facts = []
                    
                    for fact_result in factual_results:
                        fact_content = fact_result["content"].lower()
                        
                        # Check for supporting facts
                        for support_pattern in pattern_data["supporting_facts"]:
                            if support_pattern in fact_content:
                                supporting_facts.append(fact_result)
                        
                        # Check for undermining facts  
                        for undermine_pattern in pattern_data["undermining_facts"]:
                            if undermine_pattern in fact_content:
                                undermining_facts.append(fact_result)
                    
                    if supporting_facts or undermining_facts:
                        correlation = {
                            "legal_authority": legal_result.title,
                            "legal_element": pattern_name.replace("_", " ").title(),
                            "statute_reference": legal_result.metadata.get("citation", ""),
                            "supporting_facts": supporting_facts,
                            "undermining_facts": undermining_facts,
                            "strength_score": len(supporting_facts) / (len(supporting_facts) + len(undermining_facts) + 1),
                            "pattern_matched": pattern_name
                        }
                        correlations.append(correlation)
        
        return correlations
    
    def _generate_search_recommendations(self, legal_results: List[SearchResult],
                                       factual_results: List[Dict[str, Any]],
                                       correlations: List[Dict[str, Any]]) -> List[str]:
        """Generate intelligent recommendations based on search results."""
        recommendations = []
        
        # Legal research recommendations
        if legal_results:
            strong_authorities = [r for r in legal_results if r.score > 0.8]
            if strong_authorities:
                recommendations.append(f"Strong legal precedents found: Review {len(strong_authorities)} highly relevant authorities")
            
            constitutional_results = [r for r in legal_results if "constitutional" in r.content.lower()]
            if constitutional_results:
                recommendations.append("Constitutional issues identified - consider motions to suppress")
        
        # Factual investigation recommendations  
        fact_types = set(r["fact_type"] for r in factual_results)
        if "witness" in fact_types:
            recommendations.append("Witness testimony available - analyze for credibility and consistency")
        if "evidence" in fact_types:
            recommendations.append("Physical evidence found - verify chain of custody and admissibility")
        
        # Correlation-based recommendations
        strong_correlations = [c for c in correlations if c["strength_score"] > 0.7]
        for correlation in strong_correlations:
            recommendations.append(
                f"Strong factual support for {correlation['legal_element']} - "
                f"leverage in legal strategy"
            )
        
        weak_correlations = [c for c in correlations if c["strength_score"] < 0.3]
        for correlation in weak_correlations:
            recommendations.append(
                f"Weak factual support for {correlation['legal_element']} - "
                f"investigate further or consider alternative theories"
            )
        
        return recommendations
    
    def _calculate_confidence_score(self, legal_results: List[SearchResult],
                                  factual_results: List[Dict[str, Any]],
                                  correlations: List[Dict[str, Any]]) -> float:
        """Calculate overall confidence score for search results."""
        
        # Base score from legal results quality
        legal_score = 0.0
        if legal_results:
            legal_score = sum(r.score for r in legal_results) / len(legal_results)
        
        # Factual coverage score
        fact_score = min(1.0, len(factual_results) / 10.0)  # Normalize to 0-1
        
        # Correlation strength score
        correlation_score = 0.0
        if correlations:
            correlation_score = sum(c["strength_score"] for c in correlations) / len(correlations)
        
        # Weighted average
        confidence = (0.4 * legal_score + 0.3 * fact_score + 0.3 * correlation_score)
        
        return min(1.0, confidence)
    
    def _find_similar_cases(self, query: str, current_facts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Find similar cases based on factual patterns."""
        similar_cases = []
        
        try:
            with sqlite3.connect(self.fact_db_path) as conn:
                # Get all cases with similar fact patterns
                cursor = conn.execute("""
                    SELECT DISTINCT c.case_number, c.case_name, c.charges, 
                           COUNT(cf.id) as fact_matches
                    FROM cases c
                    JOIN case_facts cf ON c.case_number = cf.case_number
                    WHERE cf.content LIKE ?
                    GROUP BY c.case_number, c.case_name, c.charges
                    HAVING fact_matches >= 2
                    ORDER BY fact_matches DESC
                    LIMIT 5
                """, [f"%{query}%"])
                
                for row in cursor.fetchall():
                    similar_case = {
                        "type": "similar_case",
                        "case_number": row[0],
                        "case_name": row[1],
                        "charges": json.loads(row[2]),
                        "fact_matches": row[3],
                        "relevance_score": row[3] / 10.0  # Normalize
                    }
                    similar_cases.append(similar_case)
        
        except Exception as e:
            logger.error(f"Error finding similar cases: {e}")
        
        return similar_cases
    
    def add_case_facts(self, case_number: str, case_name: str, charges: List[str], 
                      facts: List[Dict[str, Any]]):
        """Add case facts to the searchable database."""
        try:
            with sqlite3.connect(self.fact_db_path) as conn:
                # Insert or update case
                conn.execute("""
                    INSERT OR REPLACE INTO cases 
                    (case_number, case_name, charges, case_type, status, created_date)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, [
                    case_number, case_name, json.dumps(charges),
                    "criminal", "active", datetime.now().isoformat()
                ])
                
                # Insert facts
                for fact in facts:
                    conn.execute("""
                        INSERT INTO case_facts 
                        (case_number, fact_type, content, metadata, created_date)
                        VALUES (?, ?, ?, ?, ?)
                    """, [
                        case_number,
                        fact.get("type", "general"),
                        fact.get("content", ""),
                        json.dumps(fact.get("metadata", {})),
                        datetime.now().isoformat()
                    ])
                
                conn.commit()
                logger.info(f"Added {len(facts)} facts for case {case_number}")
        
        except Exception as e:
            logger.error(f"Error adding case facts: {e}")
    
    def complex_legal_factual_query(self, legal_issue: str, fact_pattern: str, 
                                   jurisdiction: str = "Florida") -> Dict[str, Any]:
        """Handle complex queries combining legal issues with fact patterns."""
        logger.info(f"Complex query - Legal: '{legal_issue}', Facts: '{fact_pattern}'")
        
        # Search for legal authorities on the issue
        legal_query = f"{legal_issue} {jurisdiction}"
        legal_results = self._search_legal_authorities(legal_query, 15)
        
        # Search for cases with similar fact patterns
        factual_results = self._search_case_facts(fact_pattern, None, 15)
        
        # Find cases that match both legal issue and fact pattern
        combined_results = []
        for fact_result in factual_results:
            case_charges = fact_result.get("charges", [])
            if any(legal_issue.lower() in charge.lower() for charge in case_charges):
                combined_results.append(fact_result)
        
        # Analyze legal elements vs available facts
        element_analysis = self._analyze_legal_elements_vs_facts(legal_issue, factual_results)
        
        # Generate strategic recommendations
        strategic_recommendations = self._generate_strategic_recommendations(
            legal_issue, fact_pattern, legal_results, combined_results
        )
        
        return {
            "legal_issue": legal_issue,
            "fact_pattern": fact_pattern,
            "jurisdiction": jurisdiction,
            "legal_authorities": [asdict(lr) for lr in legal_results],
            "matching_cases": combined_results,
            "element_analysis": element_analysis,
            "strategic_recommendations": strategic_recommendations,
            "confidence": len(combined_results) / 10.0  # Confidence based on matches
        }
    
    def _analyze_legal_elements_vs_facts(self, legal_issue: str, factual_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze how well available facts support legal elements."""
        
        # Common legal elements for different charges
        element_patterns = {
            "possession": ["knowing possession", "controlled substance", "illegal possession"],
            "assault": ["intent to harm", "physical contact", "reasonable apprehension"],
            "dui": ["impairment", "operation of vehicle", "blood alcohol content"],
            "theft": ["unlawful taking", "property of another", "intent to deprive"],
            "burglary": ["unlawful entry", "dwelling or structure", "intent to commit crime"]
        }
        
        # Find relevant element pattern
        relevant_elements = []
        for charge_type, elements in element_patterns.items():
            if charge_type in legal_issue.lower():
                relevant_elements = elements
                break
        
        if not relevant_elements:
            relevant_elements = ["element_1", "element_2", "element_3"]  # Generic
        
        # Analyze fact support for each element
        element_analysis = {}
        for element in relevant_elements:
            supporting_facts = []
            for fact_result in factual_results:
                content = fact_result["content"].lower()
                # Simple keyword matching (could be enhanced with NLP)
                if any(word in content for word in element.split()):
                    supporting_facts.append(fact_result)
            
            element_analysis[element] = {
                "supporting_facts": len(supporting_facts),
                "strength": min(1.0, len(supporting_facts) / 3.0),
                "gaps": [] if supporting_facts else ["No supporting facts found"]
            }
        
        return element_analysis
    
    def _generate_strategic_recommendations(self, legal_issue: str, fact_pattern: str,
                                          legal_results: List[SearchResult],
                                          matching_cases: List[Dict[str, Any]]) -> List[str]:
        """Generate strategic recommendations for legal practitioners."""
        recommendations = []
        
        # Based on legal authorities found
        if len(legal_results) > 10:
            recommendations.append("Rich legal precedent available - build comprehensive legal argument")
        elif len(legal_results) < 3:
            recommendations.append("Limited legal precedent - consider novel legal arguments or distinguishing factors")
        
        # Based on similar cases
        if len(matching_cases) > 5:
            recommendations.append("Multiple similar cases found - analyze outcomes for pattern recognition")
            
            # Check charges in similar cases
            similar_charges = []
            for case in matching_cases:
                similar_charges.extend(case.get("charges", []))
            
            if similar_charges:
                recommendations.append(f"Common charges in similar cases: Consider charge-specific strategies")
        else:
            recommendations.append("Few similar cases - case may have unique factual circumstances")
        
        # Constitutional issues
        constitutional_keywords = ["search", "seizure", "miranda", "due process"]
        if any(keyword in fact_pattern.lower() for keyword in constitutional_keywords):
            recommendations.append("Potential constitutional issues identified - prioritize motion practice")
        
        # Evidence-based recommendations
        if "evidence" in fact_pattern.lower():
            recommendations.append("Focus on evidence admissibility and chain of custody issues")
        
        if "witness" in fact_pattern.lower():
            recommendations.append("Witness testimony central - prepare thorough credibility analysis")
        
        return recommendations


def main():
    """Demo of cross-system search capabilities."""
    logging.basicConfig(level=logging.INFO)
    
    # Initialize search engine
    search_engine = CrossSystemSearchEngine()
    
    # Sample case facts
    sample_facts = [
        {
            "type": "witness",
            "content": "Officer Smith observed defendant acting nervously during traffic stop. Claimed to smell marijuana.",
            "metadata": {"witness_type": "law_enforcement"}
        },
        {
            "type": "evidence", 
            "content": "Small baggie with white substance found in center console. Lab analysis pending.",
            "metadata": {"evidence_type": "physical", "location": "center console"}
        },
        {
            "type": "timeline",
            "content": "Traffic stop initiated at 2:15 PM. Search conducted at 2:20 PM. Arrest at 2:35 PM.",
            "metadata": {"event_type": "arrest_timeline"}
        }
    ]
    
    # Add sample case
    search_engine.add_case_facts(
        case_number="24CF001234",
        case_name="State v. John Doe", 
        charges=["Possession of Controlled Substance"],
        facts=sample_facts
    )
    
    # Perform unified search
    print("Performing unified search...")
    results = search_engine.unified_search(
        query="marijuana possession traffic stop",
        case_number="24CF001234"
    )
    
    print(f"\nSearch Results:")
    print(f"Legal authorities found: {len(results.legal_results)}")
    print(f"Case facts found: {len(results.factual_results)}")
    print(f"Correlations identified: {len(results.correlations)}")
    print(f"Confidence score: {results.confidence_score:.2f}")
    
    print(f"\nRecommendations:")
    for rec in results.recommendations:
        print(f"  • {rec}")
    
    # Complex query example
    print(f"\n" + "="*50)
    print("Complex Legal-Factual Query Example")
    print("="*50)
    
    complex_result = search_engine.complex_legal_factual_query(
        legal_issue="Fourth Amendment violation",
        fact_pattern="warrantless vehicle search traffic stop"
    )
    
    print(f"Legal Issue: {complex_result['legal_issue']}")
    print(f"Fact Pattern: {complex_result['fact_pattern']}")
    print(f"Matching cases: {len(complex_result['matching_cases'])}")
    print(f"Strategic recommendations: {len(complex_result['strategic_recommendations'])}")


if __name__ == "__main__":
    main()