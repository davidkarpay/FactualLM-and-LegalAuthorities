#!/usr/bin/env python3
"""
Agent 2: Legal Content Enhancement Specialist

Mission: Expand and improve Florida legal content coverage and quality.

This agent focuses on:
1. Content expansion: Additional Florida court opinions, appellate decisions, Supreme Court cases
2. Enhanced document processing: Better parsing, metadata extraction, citation linking
3. Relationship networks: Statute-to-case connections, precedent hierarchies
4. Quality assurance: Legal accuracy verification, Florida-specific citation compliance
5. Coverage analysis: Identify and fill gaps in Florida legal authority coverage
"""

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple, Set
from dataclasses import dataclass, asdict
import hashlib
import requests
from bs4 import BeautifulSoup
import time

logger = logging.getLogger(__name__)


@dataclass
class LegalDocument:
    """Enhanced legal document structure with metadata."""
    doc_id: str
    title: str
    content: str
    doc_type: str  # statute, case, rule, instruction
    jurisdiction: str
    court_level: Optional[str]  # supreme, appellate, circuit, county
    date_published: Optional[str]
    citations_out: List[str]  # Citations this document makes
    citations_in: List[str]   # Citations to this document
    topics: List[str]
    practice_areas: List[str]
    precedent_value: float    # 0.0 to 1.0 based on court level
    authority_strength: float # Overall authority strength
    metadata: Dict[str, Any]


@dataclass
class CitationLink:
    """Represents a citation relationship between documents."""
    source_doc: str
    target_doc: str
    citation_text: str
    citation_type: str  # primary, secondary, distinguishing, overruling
    context: str
    strength: float


@dataclass 
class ContentGap:
    """Represents a gap in legal content coverage."""
    gap_id: str
    gap_type: str  # coverage, quality, relationship
    description: str
    priority: str  # critical, high, medium, low
    affected_areas: List[str]
    recommended_sources: List[str]


class FloridaCourtHarvester:
    """Harvester for additional Florida court decisions and opinions."""
    
    def __init__(self):
        """Initialize court harvester."""
        self.base_urls = {
            'supreme_court': 'https://supremecourt.flcourts.gov',
            'first_dca': 'https://1dca.flcourts.gov',
            'second_dca': 'https://2dca.flcourts.gov', 
            'third_dca': 'https://3dca.flcourts.gov',
            'fourth_dca': 'https://4dca.flcourts.gov',
            'fifth_dca': 'https://5dca.flcourts.gov'
        }
        
        self.court_precedent_values = {
            'supreme_court': 1.0,
            'first_dca': 0.8,
            'second_dca': 0.8,
            'third_dca': 0.8,
            'fourth_dca': 0.8,
            'fifth_dca': 0.8,
            'circuit_court': 0.4,
            'county_court': 0.2
        }
        
    def harvest_recent_opinions(self, days_back: int = 30) -> List[Dict[str, Any]]:
        """Harvest recent court opinions from Florida courts."""
        logger.info(f"Harvesting Florida court opinions from last {days_back} days")
        
        opinions = []
        
        for court_name, base_url in self.base_urls.items():
            try:
                court_opinions = self._harvest_court_opinions(court_name, base_url, days_back)
                opinions.extend(court_opinions)
                time.sleep(2)  # Respectful crawling
            except Exception as e:
                logger.error(f"Error harvesting {court_name}: {e}")
        
        logger.info(f"Harvested {len(opinions)} recent opinions")
        return opinions
    
    def _harvest_court_opinions(self, court_name: str, base_url: str, days_back: int) -> List[Dict[str, Any]]:
        """Harvest opinions from specific court."""
        # This would implement actual web scraping of court websites
        # For demo purposes, return sample data
        
        sample_opinions = [
            {
                'title': f'Sample Opinion from {court_name}',
                'case_number': f'{court_name.upper()}-2024-001',
                'date': datetime.now().strftime('%Y-%m-%d'),
                'court': court_name,
                'content': f'Sample legal content from {court_name} regarding important legal precedent.',
                'precedent_value': self.court_precedent_values.get(court_name, 0.5),
                'url': f'{base_url}/opinion/sample'
            }
        ]
        
        return sample_opinions


class DocumentProcessor:
    """Enhanced document processing with metadata extraction and citation linking."""
    
    def __init__(self):
        """Initialize document processor."""
        # Legal citation patterns
        self.citation_patterns = {
            'florida_statute': r'(?:Fla?\.\s*Stat\.?|F\.S\.)\s*§?\s*(\d+)\.(\d+)',
            'florida_case': r'(\w+(?:\s+\w+)*)\s+v\.\s+(\w+(?:\s+\w+)*),\s*(\d+)\s+So\.\s*\d?d?\s+(\d+)',
            'us_supreme': r'(\w+(?:\s+\w+)*)\s+v\.\s+(\w+(?:\s+\w+)*),\s*(\d+)\s+U\.S\.\s+(\d+)',
            'federal_case': r'(\w+(?:\s+\w+)*)\s+v\.\s+(\w+(?:\s+\w+)*),\s*(\d+)\s+F\.\s*\d?d?\s+(\d+)',
            'florida_rule': r'(?:Fla?\.\s*R\.\s*Crim\.\s*P\.|Rule)\s*(\d+\.\d+)'
        }
        
        # Legal topic keywords
        self.topic_keywords = {
            'criminal': ['criminal', 'felony', 'misdemeanor', 'arrest', 'prosecution', 'defendant'],
            'constitutional': ['amendment', 'constitutional', 'due process', 'equal protection'],
            'evidence': ['evidence', 'admissible', 'hearsay', 'testimony', 'exhibit'],
            'procedure': ['motion', 'discovery', 'trial', 'plea', 'sentencing', 'appeal'],
            'search_seizure': ['search', 'seizure', 'warrant', 'probable cause', 'fourth amendment'],
            'dui': ['driving under influence', 'dui', 'dwi', 'intoxication', 'breath test'],
            'drug': ['controlled substance', 'narcotics', 'possession', 'trafficking', 'marijuana'],
            'domestic': ['domestic violence', 'battery', 'assault', 'restraining order'],
            'juvenile': ['juvenile', 'minor', 'delinquent', 'youthful offender']
        }
        
        # Practice area mapping
        self.practice_areas = {
            'criminal_defense': ['criminal', 'felony', 'misdemeanor', 'arrest', 'dui', 'drug'],
            'appeals': ['appeal', 'appellate', 'certiorari', 'writ', 'review'],
            'constitutional_law': ['constitutional', 'amendment', 'civil rights', 'due process'],
            'family_law': ['family', 'divorce', 'custody', 'domestic', 'juvenile'],
            'civil_litigation': ['civil', 'tort', 'contract', 'damages', 'liability']
        }
    
    def process_document(self, raw_doc: Dict[str, Any]) -> LegalDocument:
        """Process raw document into structured LegalDocument."""
        logger.debug(f"Processing document: {raw_doc.get('title', 'Untitled')}")
        
        # Extract basic information
        doc_id = self._generate_doc_id(raw_doc)
        title = raw_doc.get('title', '')
        content = raw_doc.get('content', '') or raw_doc.get('text', '')
        doc_type = self._determine_doc_type(raw_doc, content)
        
        # Extract citations
        citations_out = self._extract_citations(content)
        
        # Classify content
        topics = self._classify_topics(content)
        practice_areas = self._classify_practice_areas(content, topics)
        
        # Calculate authority metrics
        precedent_value = self._calculate_precedent_value(raw_doc, doc_type)
        authority_strength = self._calculate_authority_strength(raw_doc, citations_out, doc_type)
        
        # Enhanced metadata
        metadata = {
            'word_count': len(content.split()),
            'citation_count': len(citations_out),
            'processed_date': datetime.now().isoformat(),
            'source': raw_doc.get('source', 'unknown'),
            'quality_score': self._calculate_quality_score(content, citations_out)
        }
        
        return LegalDocument(
            doc_id=doc_id,
            title=title,
            content=content,
            doc_type=doc_type,
            jurisdiction='Florida',
            court_level=raw_doc.get('court', None),
            date_published=raw_doc.get('date', None),
            citations_out=citations_out,
            citations_in=[],  # Will be populated during relationship building
            topics=topics,
            practice_areas=practice_areas,
            precedent_value=precedent_value,
            authority_strength=authority_strength,
            metadata=metadata
        )
    
    def _generate_doc_id(self, raw_doc: Dict[str, Any]) -> str:
        """Generate unique document ID."""
        content = f"{raw_doc.get('title', '')}{raw_doc.get('content', '')}"
        return hashlib.md5(content.encode()).hexdigest()[:16]
    
    def _determine_doc_type(self, raw_doc: Dict[str, Any], content: str) -> str:
        """Determine document type from content and metadata."""
        if raw_doc.get('type'):
            return raw_doc['type']
        
        content_lower = content.lower()
        
        if 'statute' in content_lower or 'section' in content_lower:
            return 'statute'
        elif ' v. ' in content or 'plaintiff' in content_lower or 'defendant' in content_lower:
            return 'case'
        elif 'rule' in content_lower and 'procedure' in content_lower:
            return 'rule'
        elif 'instruction' in content_lower and 'jury' in content_lower:
            return 'instruction'
        else:
            return 'other'
    
    def _extract_citations(self, content: str) -> List[str]:
        """Extract legal citations from content."""
        citations = []
        
        for citation_type, pattern in self.citation_patterns.items():
            matches = re.finditer(pattern, content, re.IGNORECASE)
            for match in matches:
                citations.append(match.group(0))
        
        return list(set(citations))  # Remove duplicates
    
    def _classify_topics(self, content: str) -> List[str]:
        """Classify document topics based on content."""
        content_lower = content.lower()
        detected_topics = []
        
        for topic, keywords in self.topic_keywords.items():
            if any(keyword in content_lower for keyword in keywords):
                detected_topics.append(topic)
        
        return detected_topics
    
    def _classify_practice_areas(self, content: str, topics: List[str]) -> List[str]:
        """Classify practice areas based on content and topics."""
        content_lower = content.lower()
        detected_areas = []
        
        for area, keywords in self.practice_areas.items():
            # Check both direct keywords and topic overlap
            keyword_match = any(keyword in content_lower for keyword in keywords)
            topic_match = any(topic in topics for topic in keywords)
            
            if keyword_match or topic_match:
                detected_areas.append(area)
        
        return detected_areas
    
    def _calculate_precedent_value(self, raw_doc: Dict[str, Any], doc_type: str) -> float:
        """Calculate precedent value based on court level and document type."""
        if doc_type == 'case':
            court = raw_doc.get('court', '').lower()
            if 'supreme' in court:
                return 1.0
            elif 'appellate' in court or 'dca' in court:
                return 0.8
            elif 'circuit' in court:
                return 0.4
            elif 'county' in court:
                return 0.2
            else:
                return 0.5
        elif doc_type == 'statute':
            return 0.9  # Statutes have high authority
        elif doc_type == 'rule':
            return 0.7  # Rules have good authority
        else:
            return 0.3  # Other documents have lower authority
    
    def _calculate_authority_strength(self, raw_doc: Dict[str, Any], citations: List[str], doc_type: str) -> float:
        """Calculate overall authority strength."""
        base_strength = self._calculate_precedent_value(raw_doc, doc_type)
        
        # Adjust for citation count (more citations = more authority)
        citation_bonus = min(0.2, len(citations) * 0.02)
        
        # Adjust for document age (newer may be more relevant)
        date_str = raw_doc.get('date', '')
        if date_str:
            try:
                doc_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                years_old = (datetime.now() - doc_date).days / 365.25
                age_factor = max(0.5, 1.0 - (years_old * 0.05))  # Slight decay over time
            except:
                age_factor = 1.0
        else:
            age_factor = 0.8  # Unknown date gets moderate score
        
        return min(1.0, (base_strength + citation_bonus) * age_factor)
    
    def _calculate_quality_score(self, content: str, citations: List[str]) -> float:
        """Calculate document quality score."""
        word_count = len(content.split())
        citation_count = len(citations)
        
        # Quality factors
        length_score = min(1.0, word_count / 500.0)  # Normalize to 500 words
        citation_score = min(1.0, citation_count / 10.0)  # Normalize to 10 citations
        completeness_score = 1.0 if word_count > 100 else word_count / 100.0
        
        return (length_score + citation_score + completeness_score) / 3.0


class RelationshipBuilder:
    """Builds relationships between legal documents (citation networks, precedent hierarchies)."""
    
    def __init__(self):
        """Initialize relationship builder."""
        self.citation_links = []
        self.precedent_networks = {}
        
    def build_citation_network(self, documents: List[LegalDocument]) -> Dict[str, Any]:
        """Build citation network from documents."""
        logger.info(f"Building citation network for {len(documents)} documents")
        
        # Create document lookup
        doc_lookup = {doc.doc_id: doc for doc in documents}
        
        citation_links = []
        
        # Find citation relationships
        for source_doc in documents:
            for citation in source_doc.citations_out:
                # Try to match citation to existing documents
                target_doc = self._find_cited_document(citation, documents)
                
                if target_doc:
                    link = CitationLink(
                        source_doc=source_doc.doc_id,
                        target_doc=target_doc.doc_id,
                        citation_text=citation,
                        citation_type=self._classify_citation_type(citation, source_doc, target_doc),
                        context=self._extract_citation_context(citation, source_doc.content),
                        strength=self._calculate_citation_strength(citation, source_doc, target_doc)
                    )
                    citation_links.append(link)
                    
                    # Update target document's incoming citations
                    if target_doc.doc_id in doc_lookup:
                        doc_lookup[target_doc.doc_id].citations_in.append(source_doc.doc_id)
        
        self.citation_links = citation_links
        
        # Calculate network metrics
        network_stats = self._calculate_network_metrics(citation_links, documents)
        
        logger.info(f"Built citation network with {len(citation_links)} links")
        
        return {
            'citation_links': [asdict(link) for link in citation_links],
            'network_stats': network_stats
        }
    
    def _find_cited_document(self, citation: str, documents: List[LegalDocument]) -> Optional[LegalDocument]:
        """Find document that matches a citation."""
        # Simple matching - could be enhanced with fuzzy matching
        citation_lower = citation.lower()
        
        for doc in documents:
            # Check if citation appears in document title or metadata
            if citation_lower in doc.title.lower():
                return doc
                
            # Check for statute number matches
            if doc.doc_type == 'statute':
                # Extract statute numbers from citation and document
                citation_numbers = re.findall(r'(\d+)\.(\d+)', citation)
                doc_numbers = re.findall(r'(\d+)\.(\d+)', doc.title)
                
                if citation_numbers and doc_numbers:
                    if citation_numbers[0] == doc_numbers[0]:
                        return doc
        
        return None
    
    def _classify_citation_type(self, citation: str, source_doc: LegalDocument, target_doc: LegalDocument) -> str:
        """Classify the type of citation relationship."""
        context = self._extract_citation_context(citation, source_doc.content)
        context_lower = context.lower()
        
        if any(word in context_lower for word in ['overrule', 'overruled', 'overturn']):
            return 'overruling'
        elif any(word in context_lower for word in ['distinguish', 'different', 'unlike']):
            return 'distinguishing'
        elif any(word in context_lower for word in ['follow', 'accord', 'agree', 'consistent']):
            return 'following'
        else:
            return 'primary'  # Default citation type
    
    def _extract_citation_context(self, citation: str, content: str) -> str:
        """Extract context around a citation."""
        # Find citation in content and extract surrounding text
        citation_pos = content.find(citation)
        if citation_pos != -1:
            start = max(0, citation_pos - 100)
            end = min(len(content), citation_pos + len(citation) + 100)
            return content[start:end]
        return ""
    
    def _calculate_citation_strength(self, citation: str, source_doc: LegalDocument, target_doc: LegalDocument) -> float:
        """Calculate strength of citation relationship."""
        base_strength = 0.5
        
        # Higher strength if citing higher authority
        if target_doc.precedent_value > source_doc.precedent_value:
            base_strength += 0.3
        
        # Higher strength if same practice area
        common_areas = set(source_doc.practice_areas) & set(target_doc.practice_areas)
        if common_areas:
            base_strength += 0.2
        
        return min(1.0, base_strength)
    
    def _calculate_network_metrics(self, citation_links: List[CitationLink], documents: List[LegalDocument]) -> Dict[str, Any]:
        """Calculate citation network metrics."""
        
        # Basic metrics
        total_docs = len(documents)
        total_links = len(citation_links)
        
        # Calculate in-degree and out-degree for each document
        in_degrees = {}
        out_degrees = {}
        
        for doc in documents:
            doc_id = doc.doc_id
            in_degrees[doc_id] = len(doc.citations_in)
            out_degrees[doc_id] = len(doc.citations_out)
        
        # Find most cited documents (authorities)
        most_cited = sorted(in_degrees.items(), key=lambda x: x[1], reverse=True)[:10]
        
        # Find most citing documents
        most_citing = sorted(out_degrees.items(), key=lambda x: x[1], reverse=True)[:10]
        
        return {
            'total_documents': total_docs,
            'total_citation_links': total_links,
            'avg_citations_per_doc': total_links / total_docs if total_docs > 0 else 0,
            'most_cited_documents': most_cited,
            'most_citing_documents': most_citing,
            'network_density': (2 * total_links) / (total_docs * (total_docs - 1)) if total_docs > 1 else 0
        }


class ContentGapAnalyzer:
    """Analyzes gaps in legal content coverage."""
    
    def __init__(self):
        """Initialize gap analyzer."""
        # Expected Florida legal content areas
        self.expected_coverage = {
            'criminal_statutes': ['assault', 'battery', 'theft', 'burglary', 'robbery', 'dui', 'drug_possession'],
            'civil_statutes': ['contracts', 'torts', 'property', 'family', 'probate'],
            'constitutional_law': ['due_process', 'equal_protection', 'first_amendment', 'fourth_amendment'],
            'evidence_law': ['hearsay', 'authentication', 'privileges', 'expert_testimony'],
            'procedure': ['discovery', 'motions', 'trial', 'appeals', 'sentencing']
        }
        
    def analyze_coverage_gaps(self, documents: List[LegalDocument]) -> List[ContentGap]:
        """Analyze gaps in legal content coverage."""
        logger.info(f"Analyzing coverage gaps in {len(documents)} documents")
        
        gaps = []
        
        # Analyze topic coverage
        covered_topics = set()
        for doc in documents:
            covered_topics.update(doc.topics)
        
        # Check for missing topics in each area
        for area, expected_topics in self.expected_coverage.items():
            missing_topics = set(expected_topics) - covered_topics
            
            if missing_topics:
                gap = ContentGap(
                    gap_id=f"coverage_{area}",
                    gap_type="coverage",
                    description=f"Missing coverage in {area}: {', '.join(missing_topics)}",
                    priority="high" if len(missing_topics) > len(expected_topics) / 2 else "medium",
                    affected_areas=[area],
                    recommended_sources=[f"Florida {area} resources"]
                )
                gaps.append(gap)
        
        # Analyze quality gaps
        quality_gaps = self._analyze_quality_gaps(documents)
        gaps.extend(quality_gaps)
        
        # Analyze relationship gaps
        relationship_gaps = self._analyze_relationship_gaps(documents)
        gaps.extend(relationship_gaps)
        
        logger.info(f"Identified {len(gaps)} content gaps")
        
        return gaps
    
    def _analyze_quality_gaps(self, documents: List[LegalDocument]) -> List[ContentGap]:
        """Analyze quality-related gaps."""
        gaps = []
        
        # Find documents with low quality scores
        low_quality_docs = [doc for doc in documents if doc.metadata.get('quality_score', 1.0) < 0.3]
        
        if low_quality_docs:
            gap = ContentGap(
                gap_id="quality_low_scores",
                gap_type="quality",
                description=f"{len(low_quality_docs)} documents have low quality scores",
                priority="medium",
                affected_areas=["document_quality"],
                recommended_sources=["Enhanced document processing"]
            )
            gaps.append(gap)
        
        # Find documents with no citations
        no_citation_docs = [doc for doc in documents if len(doc.citations_out) == 0]
        
        if len(no_citation_docs) > len(documents) * 0.3:  # More than 30% have no citations
            gap = ContentGap(
                gap_id="quality_no_citations",
                gap_type="quality",
                description=f"{len(no_citation_docs)} documents lack citations",
                priority="medium",
                affected_areas=["citation_coverage"],
                recommended_sources=["Enhanced citation extraction"]
            )
            gaps.append(gap)
        
        return gaps
    
    def _analyze_relationship_gaps(self, documents: List[LegalDocument]) -> List[ContentGap]:
        """Analyze relationship-related gaps."""
        gaps = []
        
        # Find isolated documents (no incoming citations)
        isolated_docs = [doc for doc in documents if len(doc.citations_in) == 0 and doc.doc_type in ['case', 'statute']]
        
        if isolated_docs:
            gap = ContentGap(
                gap_id="relationship_isolated",
                gap_type="relationship",
                description=f"{len(isolated_docs)} documents are not cited by other documents",
                priority="low",
                affected_areas=["citation_networks"],
                recommended_sources=["Enhanced relationship building"]
            )
            gaps.append(gap)
        
        return gaps


class LegalContentEnhancer:
    """Main class coordinating legal content enhancement."""
    
    def __init__(self, data_dir: Path = Path("data")):
        """Initialize legal content enhancer."""
        self.data_dir = Path(data_dir)
        self.harvester = FloridaCourtHarvester()
        self.processor = DocumentProcessor()
        self.relationship_builder = RelationshipBuilder()
        self.gap_analyzer = ContentGapAnalyzer()
        
    def enhance_content_collection(self, force_refresh: bool = False) -> Dict[str, Any]:
        """Enhance the legal content collection."""
        logger.info("Starting legal content enhancement")
        
        # Step 1: Harvest new content
        logger.info("Harvesting new Florida court opinions...")
        new_opinions = self.harvester.harvest_recent_opinions(days_back=30)
        
        # Step 2: Load existing documents
        existing_docs = self._load_existing_documents()
        
        # Step 3: Process new documents
        logger.info("Processing new documents...")
        processed_docs = []
        for opinion in new_opinions:
            try:
                legal_doc = self.processor.process_document(opinion)
                processed_docs.append(legal_doc)
            except Exception as e:
                logger.error(f"Error processing document: {e}")
        
        # Step 4: Combine with existing documents
        all_documents = existing_docs + processed_docs
        
        # Step 5: Build relationships
        logger.info("Building citation networks...")
        network_data = self.relationship_builder.build_citation_network(all_documents)
        
        # Step 6: Analyze gaps
        logger.info("Analyzing content gaps...")
        gaps = self.gap_analyzer.analyze_coverage_gaps(all_documents)
        
        # Step 7: Save enhanced collection
        self._save_enhanced_collection(all_documents, network_data, gaps)
        
        # Generate summary report
        summary = {
            'total_documents': len(all_documents),
            'new_documents': len(processed_docs),
            'citation_links': len(network_data['citation_links']),
            'content_gaps': len(gaps),
            'coverage_by_type': self._calculate_coverage_by_type(all_documents),
            'authority_distribution': self._calculate_authority_distribution(all_documents),
            'enhancement_date': datetime.now().isoformat()
        }
        
        logger.info(f"Content enhancement complete: {summary}")
        
        return summary
    
    def _load_existing_documents(self) -> List[LegalDocument]:
        """Load existing processed documents."""
        # This would load from your existing legal database
        # For now, return empty list as placeholder
        return []
    
    def _save_enhanced_collection(self, documents: List[LegalDocument], 
                                 network_data: Dict[str, Any], 
                                 gaps: List[ContentGap]):
        """Save enhanced collection to disk."""
        # Save documents
        docs_file = self.data_dir / "enhanced_collection" / "documents.json"
        docs_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(docs_file, 'w', encoding='utf-8') as f:
            json.dump([asdict(doc) for doc in documents], f, indent=2, ensure_ascii=False)
        
        # Save network data
        network_file = self.data_dir / "enhanced_collection" / "citation_network.json"
        with open(network_file, 'w', encoding='utf-8') as f:
            json.dump(network_data, f, indent=2, ensure_ascii=False)
        
        # Save gaps analysis
        gaps_file = self.data_dir / "enhanced_collection" / "content_gaps.json"
        with open(gaps_file, 'w', encoding='utf-8') as f:
            json.dump([asdict(gap) for gap in gaps], f, indent=2, ensure_ascii=False)
        
        logger.info(f"Enhanced collection saved to {docs_file.parent}")
    
    def _calculate_coverage_by_type(self, documents: List[LegalDocument]) -> Dict[str, int]:
        """Calculate document coverage by type."""
        coverage = {}
        for doc in documents:
            coverage[doc.doc_type] = coverage.get(doc.doc_type, 0) + 1
        return coverage
    
    def _calculate_authority_distribution(self, documents: List[LegalDocument]) -> Dict[str, Any]:
        """Calculate authority strength distribution."""
        authorities = [doc.authority_strength for doc in documents]
        
        if not authorities:
            return {}
        
        return {
            'mean_authority': sum(authorities) / len(authorities),
            'high_authority_count': sum(1 for a in authorities if a > 0.8),
            'medium_authority_count': sum(1 for a in authorities if 0.5 < a <= 0.8),
            'low_authority_count': sum(1 for a in authorities if a <= 0.5)
        }


def main():
    """Demo of legal content enhancement."""
    logging.basicConfig(level=logging.INFO)
    
    enhancer = LegalContentEnhancer()
    
    print("Legal Content Enhancement Agent Demo")
    print("=" * 50)
    
    try:
        # Run content enhancement
        summary = enhancer.enhance_content_collection()
        
        print(f"\nContent Enhancement Summary:")
        print(f"  Total Documents: {summary['total_documents']}")
        print(f"  New Documents: {summary['new_documents']}")
        print(f"  Citation Links: {summary['citation_links']}")
        print(f"  Content Gaps: {summary['content_gaps']}")
        
        print(f"\nCoverage by Type:")
        for doc_type, count in summary['coverage_by_type'].items():
            print(f"  {doc_type}: {count}")
        
        print(f"\nAuthority Distribution:")
        auth_dist = summary['authority_distribution']
        if auth_dist:
            print(f"  High Authority: {auth_dist['high_authority_count']}")
            print(f"  Medium Authority: {auth_dist['medium_authority_count']}")
            print(f"  Low Authority: {auth_dist['low_authority_count']}")
            print(f"  Mean Authority: {auth_dist['mean_authority']:.3f}")
        
    except Exception as e:
        print(f"Error in demo: {e}")
        logger.error(f"Demo failed: {e}")


if __name__ == "__main__":
    main()