#!/usr/bin/env python3
"""
Comprehensive Legal Search Engine

Advanced legal search system with multi-pass validation, authority hierarchy,
and conflict resolution to prevent critical research errors.

Key Features:
- Exhaustive legal research protocol with multi-pass validation
- Authority hierarchy weighting (Constitution > Statutes > Rules > Opinions)
- Cross-reference expansion and supersession detection
- Conflict resolution for "notwithstanding" clauses
- Citation network analysis
- Comprehensive query validation

Designed to prevent failures like the statute of limitations error where
812.035(10) superseded 775.15(2)(b) but wasn't discovered in initial search.

Architecture:
1. Primary Search: Query against all 25,124+ legal documents  
2. Cross-Reference Expansion: Auto-search cited authorities
3. Supersession Detection: Check for "notwithstanding" overrides
4. Authority Validation: Ensure highest authority sources control
5. Conflict Resolution: Flag and resolve contradictory results
6. Multi-Pass Validation: Verify results through multiple search paths
"""

import json
import re
import math
from collections import defaultdict, Counter
from dataclasses import dataclass, field
from pathlib import Path  
from typing import List, Dict, Any, Optional, Set, Tuple, Union
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class LegalSearchResult:
    """Enhanced search result with authority validation and conflict detection."""
    doc_id: str
    doc_type: str                    # statute|constitution|opinion|rule|instruction
    title: str
    content: str
    citation: str
    
    # Scoring and ranking
    total_score: float               # Combined authority + relevance score
    relevance_score: float           # Text similarity/keyword match score
    authority_weight: float          # Legal authority hierarchy weight
    authority_level: int             # 1=Constitution, 2=Statute, 3=Rule, 4=Opinion, 5=Instruction
    
    # Cross-reference and conflict data
    statutes_cited: List[str] = field(default_factory=list)
    constitutional_refs: List[str] = field(default_factory=list)
    rules_cited: List[str] = field(default_factory=list)
    supersedes: List[str] = field(default_factory=list)        # What this authority supersedes
    superseded_by: List[str] = field(default_factory=list)     # What supersedes this authority
    contains_notwithstanding: bool = False                     # Contains supersession clause
    
    # Validation flags
    is_superseded: bool = False                                # This result is superseded by another
    conflict_detected: bool = False                            # Conflicts with other results
    validation_path: List[str] = field(default_factory=list)  # How this result was found/validated
    match_reasons: List[str] = field(default_factory=list)    # Why this matched the query

@dataclass  
class LegalResearchReport:
    """Comprehensive report of legal research with validation details."""
    query: str
    primary_results: List[LegalSearchResult]
    cross_referenced_results: List[LegalSearchResult]
    conflicts_detected: List[Dict[str, Any]]
    supersession_relationships: List[Dict[str, str]]
    authority_analysis: Dict[str, Any]
    validation_summary: Dict[str, Any]
    research_completeness: float     # 0.0-1.0 confidence in research thoroughness
    total_documents_searched: int
    search_duration: float


class ComprehensiveLegalSearchEngine:
    """
    Advanced legal search engine with exhaustive research validation.
    
    Implements multi-pass legal research protocol:
    1. Primary comprehensive search across all document types
    2. Cross-reference expansion of cited authorities
    3. Supersession and conflict detection
    4. Authority hierarchy validation
    5. Multi-path result verification
    
    Prevents critical legal research failures through systematic validation.
    """
    
    def __init__(self, index_path: Path):
        """Initialize with unified legal document index."""
        self.index_path = Path(index_path)
        self.documents: Dict[str, Dict] = {}
        self.cross_references: Dict[str, List[str]] = {}
        self.authority_weights = {
            1: 10.0,    # Constitution - highest authority
            2: 7.0,     # Statutes - primary legal authority
            3: 5.0,     # Rules - procedural authority  
            4: 3.0,     # Opinions - interpretive authority
            5: 1.0      # Instructions - guidance only
        }
        self.load_index()
    
    def load_index(self) -> None:
        """Load the comprehensive legal document index."""
        logger.info(f"Loading comprehensive legal index from {self.index_path}")
        
        with open(self.index_path, 'r', encoding='utf-8') as f:
            index_data = json.load(f)
        
        self.documents = index_data['documents']
        self.cross_references = index_data['cross_references']
        self.index_metadata = index_data['metadata']
        
        logger.info(f"✅ Loaded {len(self.documents)} legal documents with {len(self.cross_references)} cross-references")
        logger.info(f"📊 Document types: {self.index_metadata['statistics']['by_document_type']}")
    
    def comprehensive_legal_search(self, query: str, max_results: int = 10) -> LegalResearchReport:
        """
        Perform exhaustive legal research with multi-pass validation.
        
        This is the main entry point that implements the complete legal research protocol
        to prevent errors like missing superseding statutes.
        """
        start_time = datetime.now()
        logger.info(f"🔍 Starting comprehensive legal research for: '{query}'")
        
        # Phase 1: Primary comprehensive search
        logger.info("Phase 1: Primary search across all legal documents")
        primary_results = self._primary_search(query, max_results * 2)
        
        # Phase 2: Cross-reference expansion  
        logger.info("Phase 2: Cross-reference expansion")
        cross_ref_results = self._expand_cross_references(query, primary_results)
        
        # Phase 3: Supersession and conflict detection
        logger.info("Phase 3: Supersession and conflict detection")
        all_results = primary_results + cross_ref_results
        conflicts, supersessions = self._detect_conflicts_and_supersession(all_results)
        
        # Phase 4: Authority hierarchy validation
        logger.info("Phase 4: Authority hierarchy validation")
        authority_analysis = self._analyze_authority_hierarchy(all_results)
        
        # Phase 5: Result validation and ranking
        logger.info("Phase 5: Final validation and ranking")
        validated_results = self._validate_and_rank_results(all_results, conflicts, supersessions)
        
        # Phase 6: Research completeness assessment
        completeness_score = self._assess_research_completeness(query, validated_results, cross_ref_results)
        
        duration = (datetime.now() - start_time).total_seconds()
        
        # Create comprehensive research report
        report = LegalResearchReport(
            query=query,
            primary_results=validated_results[:max_results],
            cross_referenced_results=cross_ref_results,
            conflicts_detected=conflicts,
            supersession_relationships=supersessions,
            authority_analysis=authority_analysis,
            validation_summary={
                'total_documents_examined': len(all_results),
                'conflicts_found': len(conflicts),
                'supersessions_found': len(supersessions),
                'cross_references_expanded': len(cross_ref_results)
            },
            research_completeness=completeness_score,
            total_documents_searched=len(self.documents),
            search_duration=duration
        )
        
        logger.info(f"✅ Comprehensive legal research complete: {len(validated_results)} validated results")
        logger.info(f"⚖️  Authority analysis: {authority_analysis['highest_authority']} controls")
        logger.info(f"🔗 Cross-references: {len(cross_ref_results)} additional authorities found")
        logger.info(f"⚠️  Conflicts detected: {len(conflicts)} | Supersessions: {len(supersessions)}")
        
        return report
    
    def _primary_search(self, query: str, max_results: int) -> List[LegalSearchResult]:
        """Perform primary search across all legal document types."""
        query_lower = query.lower()
        query_terms = self._extract_query_terms(query)
        
        results = []
        for doc_id, doc_data in self.documents.items():
            try:
                # Calculate relevance score
                relevance = self._calculate_relevance_score(query_terms, doc_data)
                
                if relevance > 0.1:  # Minimum relevance threshold
                    # Get authority weight
                    authority_weight = self.authority_weights.get(doc_data['authority_level'], 1.0)
                    
                    # Combined score: relevance * authority weight
                    total_score = relevance * authority_weight
                    
                    # Determine match reasons
                    match_reasons = self._identify_match_reasons(query_terms, doc_data)
                    
                    result = LegalSearchResult(
                        doc_id=doc_id,
                        doc_type=doc_data['doc_type'],
                        title=doc_data['title'],
                        content=doc_data['content'][:1000],  # Preview only
                        citation=doc_data['citation'],
                        total_score=total_score,
                        relevance_score=relevance,
                        authority_weight=authority_weight,
                        authority_level=doc_data['authority_level'],
                        statutes_cited=doc_data.get('statutes_cited', []),
                        constitutional_refs=doc_data.get('constitutional_refs', []),
                        rules_cited=doc_data.get('rules_cited', []),
                        supersedes=doc_data.get('supersedes', []),
                        superseded_by=doc_data.get('superseded_by', []),
                        contains_notwithstanding=doc_data.get('contains_notwithstanding', False),
                        validation_path=['primary_search'],
                        match_reasons=match_reasons
                    )
                    
                    results.append(result)
                    
            except Exception as e:
                logger.error(f"Error processing document {doc_id}: {e}")
                continue
        
        # Sort by total score (relevance * authority)
        results.sort(key=lambda x: x.total_score, reverse=True)
        return results[:max_results]
    
    def _expand_cross_references(self, query: str, primary_results: List[LegalSearchResult]) -> List[LegalSearchResult]:
        """Expand search to include cross-referenced authorities."""
        cross_ref_results = []
        citations_to_check = set()
        
        # Collect all citations from primary results
        for result in primary_results:
            citations_to_check.update(result.statutes_cited)
            citations_to_check.update(result.constitutional_refs)  
            citations_to_check.update(result.rules_cited)
        
        # Also check for specific statute patterns in the query
        statute_patterns = [
            r'(\d+\.\d+(?:\(\d+\))*)',  # 812.014, 775.15(2)(b)
            r'Florida\s+Stat(?:ute)?\s*§?\s*(\d+\.\d+)',
            r'§\s*(\d+\.\d+)'
        ]
        
        for pattern in statute_patterns:
            matches = re.finditer(pattern, query, re.IGNORECASE)
            for match in matches:
                statute_num = match.group(1)
                citations_to_check.add(f"Fla. Stat. § {statute_num}")
        
        # Search for documents matching these citations
        for doc_id, doc_data in self.documents.items():
            citation = doc_data.get('citation', '')
            section_code = doc_data.get('section_code', '')
            
            # Check if this document matches any citation we're looking for
            for target_citation in citations_to_check:
                if (target_citation in citation or 
                    any(target_citation.endswith(section_code) for section_code in [section_code] if section_code)):
                    
                    authority_weight = self.authority_weights.get(doc_data['authority_level'], 1.0)
                    
                    result = LegalSearchResult(
                        doc_id=doc_id,
                        doc_type=doc_data['doc_type'],
                        title=doc_data['title'], 
                        content=doc_data['content'][:1000],
                        citation=citation,
                        total_score=5.0 * authority_weight,  # Fixed relevance for cross-references
                        relevance_score=5.0,
                        authority_weight=authority_weight,
                        authority_level=doc_data['authority_level'],
                        statutes_cited=doc_data.get('statutes_cited', []),
                        constitutional_refs=doc_data.get('constitutional_refs', []),
                        rules_cited=doc_data.get('rules_cited', []),
                        supersedes=doc_data.get('supersedes', []),
                        superseded_by=doc_data.get('superseded_by', []),
                        contains_notwithstanding=doc_data.get('contains_notwithstanding', False),
                        validation_path=['cross_reference_expansion'],
                        match_reasons=[f'Cross-referenced via {target_citation}']
                    )
                    
                    cross_ref_results.append(result)
                    break
        
        return cross_ref_results
    
    def _detect_conflicts_and_supersession(self, results: List[LegalSearchResult]) -> Tuple[List[Dict], List[Dict]]:
        """Detect conflicts and supersession relationships between results."""
        conflicts = []
        supersessions = []
        
        # Check for supersession relationships
        for i, result1 in enumerate(results):
            for j, result2 in enumerate(results):
                if i != j:
                    # Check if result1 supersedes result2
                    if (result1.supersedes and 
                        any(sup in result2.citation for sup in result1.supersedes)):
                        
                        supersessions.append({
                            'superseding_authority': result1.citation,
                            'superseded_authority': result2.citation,
                            'superseding_doc_id': result1.doc_id,
                            'superseded_doc_id': result2.doc_id,
                            'relationship_type': 'explicit_supersession'
                        })
                        
                        # Mark result2 as superseded
                        result2.is_superseded = True
                        result2.superseded_by.append(result1.citation)
                    
                    # Check for "notwithstanding" supersession
                    elif (result1.contains_notwithstanding and 
                          result1.authority_level <= result2.authority_level and
                          self._detect_topical_overlap(result1, result2)):
                        
                        supersessions.append({
                            'superseding_authority': result1.citation,
                            'superseded_authority': result2.citation, 
                            'superseding_doc_id': result1.doc_id,
                            'superseded_doc_id': result2.doc_id,
                            'relationship_type': 'notwithstanding_clause'
                        })
                        
                        result2.is_superseded = True
                        result2.superseded_by.append(result1.citation)
        
        # Check for conflicts (contradictory authorities of same level)
        for i, result1 in enumerate(results):
            for j, result2 in enumerate(results):
                if (i != j and 
                    result1.authority_level == result2.authority_level and
                    not result1.is_superseded and not result2.is_superseded and
                    self._detect_contradictory_content(result1, result2)):
                    
                    conflicts.append({
                        'authority1': result1.citation,
                        'authority2': result2.citation,
                        'doc_id1': result1.doc_id,
                        'doc_id2': result2.doc_id,
                        'conflict_type': 'contradictory_provisions',
                        'requires_resolution': True
                    })
                    
                    result1.conflict_detected = True
                    result2.conflict_detected = True
        
        return conflicts, supersessions
    
    def _analyze_authority_hierarchy(self, results: List[LegalSearchResult]) -> Dict[str, Any]:
        """Analyze authority hierarchy of results."""
        by_authority_level = defaultdict(list)
        
        for result in results:
            if not result.is_superseded:  # Only consider non-superseded results
                by_authority_level[result.authority_level].append(result)
        
        # Determine controlling authority (highest level with results)
        controlling_authority = None
        highest_level = min(by_authority_level.keys()) if by_authority_level else None
        
        if highest_level:
            controlling_authority = by_authority_level[highest_level][0]  # Highest scoring at this level
        
        authority_names = {
            1: "Constitutional",
            2: "Statutory", 
            3: "Procedural Rules",
            4: "Case Law",
            5: "Jury Instructions"
        }
        
        return {
            'highest_authority': authority_names.get(highest_level, "Unknown") if highest_level else "None",
            'controlling_result': controlling_authority.citation if controlling_authority else None,
            'by_authority_level': {
                authority_names.get(level, f"Level {level}"): len(results)
                for level, results in by_authority_level.items()
            },
            'superseded_authorities': [r.citation for r in results if r.is_superseded],
            'conflicting_authorities': [r.citation for r in results if r.conflict_detected]
        }
    
    def _validate_and_rank_results(self, results: List[LegalSearchResult], 
                                 conflicts: List[Dict], supersessions: List[Dict]) -> List[LegalSearchResult]:
        """Validate and rank results considering conflicts and supersession."""
        
        # Filter out superseded results (but keep them for reference in report)
        active_results = [r for r in results if not r.is_superseded]
        
        # Boost scores for results that supersede others
        superseding_docs = set(s['superseding_doc_id'] for s in supersessions)
        for result in active_results:
            if result.doc_id in superseding_docs:
                result.total_score *= 1.5  # Boost superseding authorities
                result.validation_path.append('supersession_validation')
        
        # Flag conflicting results for user attention
        conflicting_docs = set()
        for conflict in conflicts:
            conflicting_docs.add(conflict['doc_id1'])
            conflicting_docs.add(conflict['doc_id2'])
        
        for result in active_results:
            if result.doc_id in conflicting_docs:
                result.validation_path.append('conflict_flagged')
        
        # Final ranking: Authority level first, then total score
        active_results.sort(key=lambda x: (x.authority_level, -x.total_score))
        
        return active_results
    
    def _assess_research_completeness(self, query: str, primary_results: List[LegalSearchResult], 
                                    cross_ref_results: List[LegalSearchResult]) -> float:
        """Assess completeness and thoroughness of legal research."""
        completeness_factors = []
        
        # Factor 1: Coverage of authority levels
        authority_levels_found = set(r.authority_level for r in primary_results)
        authority_coverage = len(authority_levels_found) / 5.0  # 5 total authority levels
        completeness_factors.append(authority_coverage)
        
        # Factor 2: Cross-reference expansion completeness
        cross_ref_coverage = min(len(cross_ref_results) / max(len(primary_results), 1), 1.0)
        completeness_factors.append(cross_ref_coverage)
        
        # Factor 3: Supersession analysis
        supersession_analyzed = any(r.supersedes or r.superseded_by for r in primary_results)
        completeness_factors.append(1.0 if supersession_analyzed else 0.5)
        
        # Factor 4: Specific statute detection (for statute limitation type queries)
        if any(term in query.lower() for term in ['statute', 'limitation', 'time', 'year']):
            specific_statutes_found = any(r.doc_type == 'statute' for r in primary_results)
            completeness_factors.append(1.0 if specific_statutes_found else 0.3)
        else:
            completeness_factors.append(0.8)  # Not applicable, but don't penalize
        
        return sum(completeness_factors) / len(completeness_factors)
    
    def _extract_query_terms(self, query: str) -> List[str]:
        """Extract meaningful terms from query."""
        # Remove common legal stop words but keep important terms
        stop_words = {'the', 'of', 'and', 'or', 'in', 'on', 'at', 'to', 'for', 'with', 'by'}
        terms = re.findall(r'\b\w+\b', query.lower())
        return [term for term in terms if len(term) > 2 and term not in stop_words]
    
    def _calculate_relevance_score(self, query_terms: List[str], doc_data: Dict) -> float:
        """Calculate relevance score for document."""
        title = doc_data.get('title', '').lower()
        content = doc_data.get('content', '').lower()
        citation = doc_data.get('citation', '').lower()
        
        score = 0.0
        
        for term in query_terms:
            # Title matches (highest weight)
            if term in title:
                score += 5.0
            
            # Citation matches (high weight)  
            if term in citation:
                score += 3.0
                
            # Content matches
            content_matches = content.count(term)
            score += min(content_matches * 0.5, 5.0)  # Cap content score contribution
            
        return score
    
    def _identify_match_reasons(self, query_terms: List[str], doc_data: Dict) -> List[str]:
        """Identify why this document matched the query."""
        reasons = []
        title = doc_data.get('title', '').lower()
        content = doc_data.get('content', '').lower()  
        citation = doc_data.get('citation', '').lower()
        
        for term in query_terms:
            if term in title:
                reasons.append(f"Title contains '{term}'")
            if term in citation:
                reasons.append(f"Citation contains '{term}'")
            if term in content:
                reasons.append(f"Content mentions '{term}'")
        
        return reasons[:3]  # Limit to top 3 reasons
    
    def _detect_topical_overlap(self, result1: LegalSearchResult, result2: LegalSearchResult) -> bool:
        """Detect if two results cover overlapping legal topics.""" 
        # Simple heuristic: check for common key terms
        content1_terms = set(re.findall(r'\b\w+\b', result1.content.lower()))
        content2_terms = set(re.findall(r'\b\w+\b', result2.content.lower()))
        
        overlap = len(content1_terms & content2_terms)
        return overlap > 10  # Threshold for topical overlap
    
    def _detect_contradictory_content(self, result1: LegalSearchResult, result2: LegalSearchResult) -> bool:
        """Detect if two results contain contradictory provisions."""
        # Look for contradictory language patterns
        contradictory_indicators = [
            (r'\b(?:shall|must|required)\b', r'\b(?:shall not|must not|prohibited|forbidden)\b'),
            (r'\b(?:permitted|allowed|may)\b', r'\b(?:not permitted|not allowed|may not)\b'),
            (r'\b(?:\d+)\s+years?\b', r'\b(?:\d+)\s+years?\b')  # Different time periods
        ]
        
        content1 = result1.content.lower()
        content2 = result2.content.lower()
        
        for positive_pattern, negative_pattern in contradictory_indicators:
            if (re.search(positive_pattern, content1) and re.search(negative_pattern, content2)) or \
               (re.search(negative_pattern, content1) and re.search(positive_pattern, content2)):
                return True
                
        return False


def test_comprehensive_search():
    """Test the comprehensive legal search with the critical statute of limitations query."""
    print("🧪 Testing Comprehensive Legal Search Engine")
    
    # Initialize search engine
    index_path = Path("data/unified_legal_index.json")
    if not index_path.exists():
        print("❌ Unified legal index not found. Please run unified_legal_index.py first.")
        return
        
    search_engine = ComprehensiveLegalSearchEngine(index_path)
    
    # Test the critical query that previously failed
    test_query = "What is the statute of limitations for Florida Statute 812.014(1) and (2)(c), a third degree felony?"
    
    print(f"\n🔍 Testing Query: {test_query}")
    print("=" * 80)
    
    # Perform comprehensive search
    report = search_engine.comprehensive_legal_search(test_query, max_results=5)
    
    # Display results
    print(f"📊 Research Summary:")
    print(f"   • Total documents searched: {report.total_documents_searched:,}")
    print(f"   • Primary results found: {len(report.primary_results)}")
    print(f"   • Cross-referenced authorities: {len(report.cross_referenced_results)}")
    print(f"   • Conflicts detected: {len(report.conflicts_detected)}")
    print(f"   • Supersession relationships: {len(report.supersession_relationships)}")
    print(f"   • Research completeness: {report.research_completeness:.1%}")
    print(f"   • Search duration: {report.search_duration:.2f}s")
    
    print(f"\n⚖️ Authority Analysis:")
    print(f"   • Controlling authority: {report.authority_analysis['controlling_result']}")
    print(f"   • Highest authority type: {report.authority_analysis['highest_authority']}")
    
    if report.supersession_relationships:
        print(f"\n🔄 Supersession Relationships Found:")
        for supersession in report.supersession_relationships[:3]:
            print(f"   • {supersession['superseding_authority']} supersedes {supersession['superseded_authority']}")
    
    print(f"\n📋 Top Results:")
    for i, result in enumerate(report.primary_results, 1):
        print(f"\n{i}. {result.title}")
        print(f"   📄 Citation: {result.citation}")
        print(f"   📊 Score: {result.total_score:.2f} (Authority: {result.authority_weight:.1f}x)")
        print(f"   🏛️ Authority Level: {result.authority_level} ({'Constitutional' if result.authority_level==1 else 'Statutory' if result.authority_level==2 else 'Rule/Opinion/Instruction'})")
        if result.superseded_by:
            print(f"   ⚠️  SUPERSEDED BY: {', '.join(result.superseded_by)}")
        if result.supersedes:
            print(f"   🎯 SUPERSEDES: {', '.join(result.supersedes)}")
        print(f"   💡 Match reasons: {'; '.join(result.match_reasons[:2])}")
        print(f"   📝 Preview: {result.content[:200]}...")
    
    # Check if we found the critical 812.035(10) vs 775.15 relationship
    found_812_035 = any("812.035" in r.citation for r in report.primary_results + report.cross_referenced_results)
    found_775_15 = any("775.15" in r.citation for r in report.primary_results + report.cross_referenced_results)
    found_supersession = any("812.035" in s['superseding_authority'] and "775.15" in s['superseded_authority'] 
                            for s in report.supersession_relationships)
    
    print(f"\n✅ Critical Test Results:")
    print(f"   • Found 812.035 (Anti-Fencing Act): {'✅' if found_812_035 else '❌'}")
    print(f"   • Found 775.15 (General Limitations): {'✅' if found_775_15 else '❌'}")
    print(f"   • Detected 812.035 supersedes 775.15: {'✅' if found_supersession else '❌'}")
    
    success = found_812_035 and found_supersession
    print(f"\n🎯 Overall Test Result: {'✅ SUCCESS' if success else '❌ NEEDS IMPROVEMENT'}")
    
    if success:
        print("🎉 The comprehensive legal search successfully prevents the statute of limitations error!")
    else:
        print("⚠️ Additional tuning needed to ensure critical legal authorities are found.")


if __name__ == "__main__":
    test_comprehensive_search()