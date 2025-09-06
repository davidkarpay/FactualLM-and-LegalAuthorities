#!/usr/bin/env python3
"""
Citation Analysis and Recursive Search System

Analyzes citations in discovered cases to find additional relevant precedents
through recursive citation searching. Implements "Shepardizing" equivalent
using open access sources.

Focus: Florida appellate plea vacation standards research
"""

import json
import re
import logging
from pathlib import Path
from typing import Dict, List, Set, Optional, Tuple
from dataclasses import dataclass, asdict
from collections import defaultdict, Counter
import networkx as nx
from datetime import datetime
import requests
import time

logger = logging.getLogger(__name__)

@dataclass
class CitationReference:
    """Individual citation reference found in case text"""
    citing_case_id: str
    cited_case: str
    citation_context: str
    citation_type: str  # 'precedent', 'statute', 'rule', 'secondary'
    relevance_score: float
    page_number: Optional[str] = None
    paragraph_number: Optional[str] = None

@dataclass
class CitationAnalysisResult:
    """Results of citation analysis for a single case"""
    case_id: str
    case_title: str
    total_citations_found: int
    relevant_citations: List[CitationReference]
    precedent_citations: List[str]
    statute_citations: List[str] 
    rule_citations: List[str]
    authority_score: float  # Based on how often this case is cited

class CitationAnalysisEngine:
    """Engine for analyzing citations and performing recursive searches"""
    
    # Florida citation patterns
    CITATION_PATTERNS = {
        'florida_supreme': [
            r'\b(\d+)\s+So\.\s*3d\s+(\d+)\s*\(Fla\.\s*(\d{4})\)',
            r'\b(\d+)\s+So\.\s*2d\s+(\d+)\s*\(Fla\.\s*(\d{4})\)',
            r'\b(\d+)\s+So\.\s+(\d+)\s*\(Fla\.\s*(\d{4})\)'
        ],
        'florida_dca': [
            r'\b(\d+)\s+So\.\s*3d\s+(\d+)\s*\(Fla\.\s*(\d+[a-z]*)\s*DCA\s*(\d{4})\)',
            r'\b(\d+)\s+So\.\s*2d\s+(\d+)\s*\(Fla\.\s*(\d+[a-z]*)\s*DCA\s*(\d{4})\)',
            r'\b(\d+)\s+So\.\s+(\d+)\s*\(Fla\.\s*(\d+[a-z]*)\s*DCA\s*(\d{4})\)'
        ],
        'federal': [
            r'\b(\d+)\s+F\.\s*3d\s+(\d+)\s*\((\d+[a-z]*)\s*Cir\.\s*(\d{4})\)',
            r'\b(\d+)\s+F\.\s*2d\s+(\d+)\s*\((\d+[a-z]*)\s*Cir\.\s*(\d{4})\)',
            r'\b(\d+)\s+U\.S\.\s+(\d+)\s*\((\d{4})\)'
        ],
        'statutes': [
            r'\b(Fla\.\s*Stat\.\s*§?\s*(\d+\.\d+)(?:\(\w+\))*)',
            r'\b(Florida\s+Statute\s+(\d+\.\d+)(?:\(\w+\))*)',
            r'\b(§\s*(\d+\.\d+)(?:\(\w+\))*)',
            r'\b((\d+\.\d+)\s*(?:\(\w+\))*,?\s*Fla?\.\s*Stat)'
        ],
        'rules': [
            r'\b(Fla\.\s*R\.\s*Crim\.\s*P\.\s*(\d+\.\d+)(?:\([^)]+\))*)',
            r'\b(Florida\s+Rule\s+of\s+Criminal\s+Procedure\s+(\d+\.\d+)(?:\([^)]+\))*)',
            r'\b(Rule\s+(\d+\.\d+)(?:\([^)]+\))*)',
            r'\b(Fla\.\s*R\.\s*App\.\s*P\.\s*(\d+\.\d+)(?:\([^)]+\))*)'
        ]
    }
    
    # Plea vacation specific terms for context relevance
    RELEVANCE_TERMS = [
        'vacate plea', 'withdraw plea', 'set aside plea',
        'manifest injustice', 'good cause', 'involuntary plea',
        'ineffective assistance', 'Rule 3.170', 'Rule 3.850',
        'plea colloquy', 'plea agreement', 'plea withdrawal'
    ]
    
    def __init__(self, courtlistener_session: Optional[requests.Session] = None):
        """Initialize citation analysis engine"""
        self.session = courtlistener_session or requests.Session()
        self.citation_network = nx.DiGraph()  # Directed graph for citation relationships
        self.analyzed_cases: Dict[str, CitationAnalysisResult] = {}
        self.discovered_cases: Set[str] = set()  # Cases found through citation analysis
        
        # Statistics
        self.stats = {
            'cases_analyzed': 0,
            'total_citations_found': 0,
            'relevant_citations': 0,
            'new_cases_discovered': 0,
            'recursive_searches_performed': 0
        }
        
        logger.info("Citation Analysis Engine initialized")

    def extract_citations_from_text(self, case_text: str, case_id: str) -> List[CitationReference]:
        """Extract all citations from case text"""
        if not case_text:
            return []
        
        citations = []
        
        # Process text in paragraphs for context
        paragraphs = case_text.split('\n\n')
        
        for para_idx, paragraph in enumerate(paragraphs):
            # Check each citation pattern
            for citation_type, patterns in self.CITATION_PATTERNS.items():
                for pattern in patterns:
                    matches = re.finditer(pattern, paragraph, re.IGNORECASE)
                    
                    for match in matches:
                        cited_case = match.group(0)
                        
                        # Extract context around citation (±100 characters)
                        start = max(0, match.start() - 100)
                        end = min(len(paragraph), match.end() + 100)
                        context = paragraph[start:end]
                        
                        # Calculate relevance score based on context
                        relevance_score = self._calculate_citation_relevance(context)
                        
                        # Determine citation type
                        if citation_type in ['florida_supreme', 'florida_dca', 'federal']:
                            cit_type = 'precedent'
                        elif citation_type == 'statutes':
                            cit_type = 'statute'
                        elif citation_type == 'rules':
                            cit_type = 'rule'
                        else:
                            cit_type = 'secondary'
                        
                        citation_ref = CitationReference(
                            citing_case_id=case_id,
                            cited_case=cited_case,
                            citation_context=context,
                            citation_type=cit_type,
                            relevance_score=relevance_score,
                            paragraph_number=str(para_idx + 1)
                        )
                        
                        citations.append(citation_ref)
                        self.stats['total_citations_found'] += 1
                        
                        if relevance_score > 0.3:  # Threshold for relevance
                            self.stats['relevant_citations'] += 1
        
        return citations

    def _calculate_citation_relevance(self, context: str) -> float:
        """Calculate how relevant a citation is to plea vacation"""
        if not context:
            return 0.0
        
        context_lower = context.lower()
        relevance_score = 0.0
        
        # Check for plea vacation specific terms
        for term in self.RELEVANCE_TERMS:
            if term.lower() in context_lower:
                # Weight by term importance
                if 'vacate' in term or 'withdraw' in term:
                    relevance_score += 2.0
                elif 'manifest injustice' in term:
                    relevance_score += 1.5
                elif 'rule' in term:
                    relevance_score += 1.0
                else:
                    relevance_score += 0.5
        
        # Check for negative indicators (not relevant)
        negative_terms = ['distinguish', 'inapplicable', 'not applicable', 'different']
        for neg_term in negative_terms:
            if neg_term in context_lower:
                relevance_score *= 0.5
        
        # Normalize to 0-1 range
        relevance_score = min(1.0, relevance_score / 5.0)
        
        return round(relevance_score, 3)

    def analyze_case_citations(self, case_data: Dict) -> CitationAnalysisResult:
        """Analyze citations for a single case"""
        case_id = case_data.get('case_id', '')
        case_title = case_data.get('title', '')
        case_text = case_data.get('full_text', '')
        
        logger.debug(f"Analyzing citations in: {case_title}")
        
        # Extract all citations
        all_citations = self.extract_citations_from_text(case_text, case_id)
        
        # Filter and categorize citations
        relevant_citations = [c for c in all_citations if c.relevance_score > 0.3]
        precedent_citations = [c.cited_case for c in all_citations if c.citation_type == 'precedent']
        statute_citations = [c.cited_case for c in all_citations if c.citation_type == 'statute']
        rule_citations = [c.cited_case for c in all_citations if c.citation_type == 'rule']
        
        # Add citations to network graph
        for citation in all_citations:
            self.citation_network.add_edge(
                case_id,
                citation.cited_case,
                weight=citation.relevance_score,
                context=citation.citation_context[:200]  # Truncate for storage
            )
        
        result = CitationAnalysisResult(
            case_id=case_id,
            case_title=case_title,
            total_citations_found=len(all_citations),
            relevant_citations=relevant_citations,
            precedent_citations=precedent_citations,
            statute_citations=statute_citations,
            rule_citations=rule_citations,
            authority_score=0.0  # Will be calculated later
        )
        
        self.analyzed_cases[case_id] = result
        self.stats['cases_analyzed'] += 1
        
        return result

    def calculate_authority_scores(self):
        """Calculate authority scores based on citation frequency"""
        # Count how often each case is cited
        citation_counts = Counter()
        
        for case_id, analysis in self.analyzed_cases.items():
            for citation in analysis.relevant_citations:
                citation_counts[citation.cited_case] += citation.relevance_score
        
        # Update authority scores
        for case_id, analysis in self.analyzed_cases.items():
            # Cases that are cited more frequently have higher authority
            analysis.authority_score = citation_counts.get(case_id, 0.0)
        
        logger.info(f"Authority scores calculated for {len(self.analyzed_cases)} cases")

    def find_most_cited_cases(self, top_n: int = 10) -> List[Tuple[str, float]]:
        """Find the most frequently cited cases"""
        citation_counts = Counter()
        
        for analysis in self.analyzed_cases.values():
            for citation in analysis.relevant_citations:
                citation_counts[citation.cited_case] += citation.relevance_score
        
        return citation_counts.most_common(top_n)

    def recursive_citation_search(self, initial_cases: List[Dict], 
                                max_depth: int = 2) -> List[str]:
        """Perform recursive search through citation networks"""
        logger.info(f"Starting recursive citation search (max depth: {max_depth})")
        
        # Track cases at each depth level
        cases_by_depth = {0: set()}
        newly_discovered = []
        
        # Start with initial cases
        for case in initial_cases:
            case_id = case.get('case_id', '')
            if case_id:
                cases_by_depth[0].add(case_id)
        
        # Analyze initial cases to build citation network
        for case in initial_cases:
            self.analyze_case_citations(case)
        
        # Recursively search through citations
        for depth in range(max_depth):
            current_depth_cases = cases_by_depth.get(depth, set())
            if not current_depth_cases:
                break
            
            next_depth_cases = set()
            
            # For each case at current depth, find its most relevant citations
            for case_id in current_depth_cases:
                if case_id not in self.analyzed_cases:
                    continue
                
                analysis = self.analyzed_cases[case_id]
                
                # Get top cited cases (only highly relevant ones)
                top_citations = [
                    c for c in analysis.relevant_citations 
                    if c.relevance_score > 0.5
                ][:5]  # Limit to top 5 to prevent explosion
                
                for citation in top_citations:
                    cited_case = citation.cited_case
                    
                    # Skip if we've already seen this case
                    all_seen_cases = set()
                    for d in cases_by_depth.values():
                        all_seen_cases.update(d)
                    
                    if cited_case not in all_seen_cases:
                        next_depth_cases.add(cited_case)
                        newly_discovered.append(cited_case)
                        self.stats['new_cases_discovered'] += 1
                        
                        logger.debug(f"Discovered case at depth {depth + 1}: {cited_case}")
            
            if next_depth_cases:
                cases_by_depth[depth + 1] = next_depth_cases
                self.stats['recursive_searches_performed'] += 1
            else:
                logger.info(f"No new cases found at depth {depth + 1}, stopping recursion")
                break
        
        logger.info(f"Recursive search complete. Discovered {len(newly_discovered)} new cases.")
        return newly_discovered

    def identify_citation_clusters(self) -> Dict[str, List[str]]:
        """Identify clusters of highly interconnected cases"""
        if not self.citation_network.nodes():
            return {}
        
        # Use NetworkX to find strongly connected components
        try:
            # Convert to undirected for clustering
            undirected_graph = self.citation_network.to_undirected()
            
            # Find communities/clusters
            import networkx.algorithms.community as community
            clusters = list(community.greedy_modularity_communities(undirected_graph))
            
            # Convert to dictionary format
            cluster_dict = {}
            for i, cluster in enumerate(clusters):
                if len(cluster) > 1:  # Only include multi-node clusters
                    cluster_dict[f"cluster_{i+1}"] = list(cluster)
            
            logger.info(f"Identified {len(cluster_dict)} citation clusters")
            return cluster_dict
            
        except Exception as e:
            logger.error(f"Error in cluster analysis: {e}")
            return {}

    def analyze_statutory_precedent_relationship(self) -> Dict[str, List[str]]:
        """Analyze relationship between statutory citations and case precedents"""
        statute_case_map = defaultdict(list)
        
        for analysis in self.analyzed_cases.values():
            case_statutes = analysis.statute_citations
            case_id = analysis.case_id
            
            for statute in case_statutes:
                # Normalize statute citation
                statute_norm = re.sub(r'\s+', ' ', statute.strip())
                statute_case_map[statute_norm].append(case_id)
        
        # Filter to only include statutes mentioned in multiple cases
        significant_statutes = {
            statute: cases for statute, cases in statute_case_map.items()
            if len(cases) > 1
        }
        
        logger.info(f"Found {len(significant_statutes)} statutes cited in multiple cases")
        return dict(significant_statutes)

    def generate_citation_report(self) -> str:
        """Generate comprehensive citation analysis report"""
        report = ["Citation Analysis Report"]
        report.append("=" * 40)
        report.append("")
        
        # Overall statistics
        report.append("📊 Citation Analysis Statistics:")
        for key, value in self.stats.items():
            report.append(f"   {key.replace('_', ' ').title()}: {value:,}")
        report.append("")
        
        # Most cited cases
        most_cited = self.find_most_cited_cases(10)
        if most_cited:
            report.append("🏆 Most Frequently Cited Cases:")
            for i, (case, score) in enumerate(most_cited, 1):
                report.append(f"   {i}. {case} (Score: {score:.1f})")
            report.append("")
        
        # Citation clusters
        clusters = self.identify_citation_clusters()
        if clusters:
            report.append("🔗 Citation Clusters:")
            for cluster_name, cases in clusters.items():
                report.append(f"   {cluster_name}: {len(cases)} cases")
                for case in cases[:3]:  # Show first 3
                    report.append(f"      • {case}")
                if len(cases) > 3:
                    report.append(f"      • ... and {len(cases) - 3} more")
            report.append("")
        
        # Statutory analysis
        statute_analysis = self.analyze_statutory_precedent_relationship()
        if statute_analysis:
            report.append("📖 Key Statutes and Related Cases:")
            for statute, cases in list(statute_analysis.items())[:5]:  # Top 5
                report.append(f"   {statute}: {len(cases)} cases")
                for case in cases[:2]:  # Show first 2
                    case_title = self.analyzed_cases.get(case, {}).case_title or case
                    report.append(f"      • {case_title}")
            report.append("")
        
        # Network statistics
        if self.citation_network.nodes():
            report.append("🕸️ Citation Network Statistics:")
            report.append(f"   Nodes (cases/citations): {self.citation_network.number_of_nodes()}")
            report.append(f"   Edges (citation relationships): {self.citation_network.number_of_edges()}")
            
            # Find most central nodes
            try:
                centrality = nx.degree_centrality(self.citation_network)
                top_central = sorted(centrality.items(), key=lambda x: x[1], reverse=True)[:5]
                
                report.append("   Most Central Cases:")
                for case, centrality_score in top_central:
                    report.append(f"      • {case} (Centrality: {centrality_score:.3f})")
            except Exception as e:
                logger.error(f"Error calculating centrality: {e}")
        
        return "\n".join(report)

    def save_citation_analysis(self, output_path: str):
        """Save complete citation analysis results"""
        analysis_data = {
            'analysis_metadata': {
                'analysis_date': datetime.now().isoformat(),
                'statistics': self.stats,
                'network_stats': {
                    'nodes': self.citation_network.number_of_nodes(),
                    'edges': self.citation_network.number_of_edges()
                }
            },
            'case_analyses': {
                case_id: asdict(analysis) 
                for case_id, analysis in self.analyzed_cases.items()
            },
            'citation_clusters': self.identify_citation_clusters(),
            'statute_precedent_map': self.analyze_statutory_precedent_relationship(),
            'most_cited_cases': self.find_most_cited_cases(20)
        }
        
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(analysis_data, f, indent=2)
        
        logger.info(f"💾 Citation analysis saved to: {output_path}")


def main():
    """Main execution function for citation analysis"""
    print("🔗 Citation Analysis and Recursive Search System")
    print("Analyzing plea vacation citation networks")
    print("=" * 55)
    
    # Initialize citation engine
    engine = CitationAnalysisEngine()
    
    # Load initial case data
    cases_path = "data/florida_appellate_plea_vacation_results.json"
    if not Path(cases_path).exists():
        print(f"❌ Case data not found: {cases_path}")
        print("Please run florida_appellate_exhaustive_search.py first.")
        return False
    
    with open(cases_path, 'r') as f:
        case_data = json.load(f)
    
    initial_cases = case_data.get('cases', [])
    print(f"📚 Loaded {len(initial_cases)} initial cases for citation analysis")
    
    try:
        # Analyze citations in initial cases
        for case in initial_cases:
            engine.analyze_case_citations(case)
        
        # Calculate authority scores
        engine.calculate_authority_scores()
        
        # Perform recursive search
        newly_discovered = engine.recursive_citation_search(initial_cases, max_depth=2)
        
        # Generate and save results
        output_path = "data/citation_analysis_results.json"
        engine.save_citation_analysis(output_path)
        
        # Generate report
        report = engine.generate_citation_report()
        print("\n" + report)
        
        # Save report
        report_path = "data/citation_analysis_report.txt"
        with open(report_path, 'w') as f:
            f.write(report)
        
        print(f"\n💾 Citation analysis saved to: {output_path}")
        print(f"📊 Analysis report saved to: {report_path}")
        
        if newly_discovered:
            print(f"🆕 Discovered {len(newly_discovered)} additional cases through citations:")
            for case in newly_discovered[:10]:  # Show first 10
                print(f"   • {case}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Citation analysis failed: {e}")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)