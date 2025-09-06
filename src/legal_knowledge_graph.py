#!/usr/bin/env python3
"""
Legal Knowledge Graph Builder

Creates and manages relationships between Florida legal documents:
- Statute-to-Rule cross-references
- Rule-to-Instruction mappings  
- Opinion-to-Statute citations
- Procedural workflow connections
- Legal precedence hierarchies

Enhances RAG system with intelligent relationship discovery and weighting.
"""

import json
import re
from collections import defaultdict, Counter
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Dict, Any, Optional, Set, Tuple
import hashlib

from unified_legal_rag import UnifiedLegalRAG


@dataclass
class LegalRelationship:
    """Represents a relationship between legal documents."""
    source_id: str
    source_type: str
    target_id: str
    target_type: str
    relationship_type: str
    strength: float
    metadata: Dict[str, Any] = None


@dataclass
class LegalConcept:
    """Represents a legal concept with associated documents."""
    concept_id: str
    concept_name: str
    document_ids: List[str]
    related_concepts: List[str]
    importance_score: float


class LegalKnowledgeGraph:
    """Builds and manages knowledge graph of Florida legal documents."""
    
    def __init__(self, data_dir: Path = Path("data")):
        self.data_dir = Path(data_dir)
        self.rag_system = UnifiedLegalRAG(data_dir)
        
        # Knowledge graph components
        self.relationships: List[LegalRelationship] = []
        self.concepts: Dict[str, LegalConcept] = {}
        self.document_graph: Dict[str, Dict[str, float]] = defaultdict(dict)
        
        # Legal pattern matchers
        self.statute_pattern = re.compile(r'(\d+\.\d+|\d+\.\d+\(\w+\))')
        self.rule_pattern = re.compile(r'[Rr]ule\s+(\d+\.\d+)')
        self.instruction_pattern = re.compile(r'[Ii]nstruction\s+(\d+\.\d+)')
        self.case_citation_pattern = re.compile(r'([A-Z]\w+\s+v\.?\s+[A-Z]\w+)')
        
        # Constitutional reference patterns
        self.us_const_pattern = re.compile(r'U\.?S\.?\s+Const(?:itution)?\.?\s+(?:art(?:icle)?\.?\s+([IVX]+)|amend(?:ment)?\.?\s+([IVX]+|\d+))', re.IGNORECASE)
        self.fl_const_pattern = re.compile(r'Fl(?:a|orida)?\.?\s+Const(?:itution)?\.?\s+(?:art(?:icle)?\.?\s+([IVX]+)|§\s*(\d+))', re.IGNORECASE)
        self.fourth_amendment_pattern = re.compile(r'[Ff]ourth\s+[Aa]mendment')
        self.fifth_amendment_pattern = re.compile(r'[Ff]ifth\s+[Aa]mendment')
        self.sixth_amendment_pattern = re.compile(r'[Ss]ixth\s+[Aa]mendment')
        
        print("Building legal knowledge graph...")
        self._build_knowledge_graph()
    
    def _build_knowledge_graph(self):
        """Build the complete knowledge graph from all legal documents."""
        
        # Extract relationships from all document types
        self._extract_explicit_references()
        self._extract_topical_relationships() 
        self._extract_procedural_workflows()
        self._build_legal_concepts()
        self._calculate_relationship_weights()
        
        print(f"✓ Knowledge graph built:")
        print(f"  {len(self.relationships)} relationships")
        print(f"  {len(self.concepts)} legal concepts")
        print(f"  {len(self.document_graph)} documents with connections")
    
    def _extract_explicit_references(self):
        """Extract explicit cross-references between documents."""
        
        for doc_type, documents in self.rag_system.documents.items():
            for doc in documents:
                doc_id = doc.get('doc_id', doc.get('id', ''))
                content = doc.get('content', '').lower()
                title = doc.get('title', '').lower()
                combined_text = f"{title} {content}"
                
                # Find statute references
                statute_refs = self.statute_pattern.findall(combined_text)
                for ref in statute_refs:
                    self.relationships.append(LegalRelationship(
                        source_id=doc_id,
                        source_type=doc_type,
                        target_id=f"statute_{ref}",
                        target_type="statute",
                        relationship_type="references_statute",
                        strength=0.8,
                        metadata={"reference": ref}
                    ))
                
                # Find rule references  
                rule_refs = self.rule_pattern.findall(combined_text)
                for ref in rule_refs:
                    self.relationships.append(LegalRelationship(
                        source_id=doc_id,
                        source_type=doc_type,
                        target_id=f"rule_{ref}",
                        target_type="criminal_rule",
                        relationship_type="references_rule",
                        strength=0.8,
                        metadata={"reference": ref}
                    ))
                
                # Find instruction references
                instruction_refs = self.instruction_pattern.findall(combined_text)
                for ref in instruction_refs:
                    self.relationships.append(LegalRelationship(
                        source_id=doc_id,
                        source_type=doc_type,
                        target_id=f"jury_{ref}",
                        target_type="jury_instruction",
                        relationship_type="references_instruction",
                        strength=0.8,
                        metadata={"reference": ref}
                    ))
                
                # Find U.S. Constitution references
                us_const_refs = self.us_const_pattern.findall(combined_text)
                for ref in us_const_refs:
                    article_or_amend = ref[0] if ref[0] else ref[1]
                    if article_or_amend:
                        self.relationships.append(LegalRelationship(
                            source_id=doc_id,
                            source_type=doc_type,
                            target_id=f"us_const_{article_or_amend}",
                            target_type="us_constitution",
                            relationship_type="references_us_constitution",
                            strength=0.9,
                            metadata={"reference": f"U.S. Const. {article_or_amend}"}
                        ))
                
                # Find specific amendment references
                if self.fourth_amendment_pattern.search(combined_text):
                    self.relationships.append(LegalRelationship(
                        source_id=doc_id,
                        source_type=doc_type,
                        target_id="us_const_amend_4",
                        target_type="us_constitution",
                        relationship_type="references_fourth_amendment",
                        strength=1.0,
                        metadata={"reference": "Fourth Amendment"}
                    ))
                
                if self.fifth_amendment_pattern.search(combined_text):
                    self.relationships.append(LegalRelationship(
                        source_id=doc_id,
                        source_type=doc_type,
                        target_id="us_const_amend_5",
                        target_type="us_constitution",
                        relationship_type="references_fifth_amendment",
                        strength=1.0,
                        metadata={"reference": "Fifth Amendment"}
                    ))
                
                if self.sixth_amendment_pattern.search(combined_text):
                    self.relationships.append(LegalRelationship(
                        source_id=doc_id,
                        source_type=doc_type,
                        target_id="us_const_amend_6",
                        target_type="us_constitution",
                        relationship_type="references_sixth_amendment",
                        strength=1.0,
                        metadata={"reference": "Sixth Amendment"}
                    ))
                
                # Find Florida Constitution references
                fl_const_refs = self.fl_const_pattern.findall(combined_text)
                for ref in fl_const_refs:
                    article_or_section = ref[0] if ref[0] else ref[1]
                    if article_or_section:
                        self.relationships.append(LegalRelationship(
                            source_id=doc_id,
                            source_type=doc_type,
                            target_id=f"fl_const_{article_or_section}",
                            target_type="florida_constitution",
                            relationship_type="references_fl_constitution",
                            strength=0.9,
                            metadata={"reference": f"Fla. Const. {article_or_section}"}
                        ))
                
                # Extract from metadata cross-references
                metadata = doc.get('metadata', {})
                for cross_ref in metadata.get('cross_references', []):
                    self.relationships.append(LegalRelationship(
                        source_id=doc_id,
                        source_type=doc_type,
                        target_id=cross_ref,
                        target_type="unknown",
                        relationship_type="cross_reference",
                        strength=0.9,
                        metadata={"source": "metadata"}
                    ))
                
                # Extract statute references from metadata
                for statute_ref in metadata.get('statutes_referenced', []):
                    self.relationships.append(LegalRelationship(
                        source_id=doc_id,
                        source_type=doc_type,
                        target_id=statute_ref,
                        target_type="statute", 
                        relationship_type="implements_statute",
                        strength=1.0,
                        metadata={"source": "metadata"}
                    ))
    
    def _extract_topical_relationships(self):
        """Extract relationships based on shared legal topics and concepts."""
        
        # Define legal topic keywords
        legal_topics = {
            "search_seizure": ["search", "seizure", "warrant", "probable cause", "reasonable suspicion"],
            "miranda_rights": ["miranda", "custodial interrogation", "right to counsel", "right to remain silent"],
            "evidence": ["evidence", "admissible", "hearsay", "authentication", "best evidence"],
            "jury_trial": ["jury", "trial", "verdict", "deliberation", "voir dire"],
            "sentencing": ["sentence", "punishment", "guidelines", "mitigation", "aggravation"],
            "plea_bargaining": ["plea", "negotiation", "agreement", "allocution"],
            "discovery": ["discovery", "deposition", "interrogatory", "production", "inspection"],
            "pretrial": ["pretrial", "motion", "suppress", "dismiss", "continuance"],
            "appeal": ["appeal", "appellate", "review", "reversal", "remand"],
            "constitutional": ["constitutional", "due process", "equal protection", "cruel unusual"]
        }
        
        # Build document topic profiles
        doc_topics = defaultdict(dict)
        
        for doc_type, documents in self.rag_system.documents.items():
            for doc in documents:
                doc_id = doc.get('doc_id', doc.get('id', ''))
                content = doc.get('content', '').lower()
                title = doc.get('title', '').lower()
                combined_text = f"{title} {content}"
                
                # Score each topic
                for topic, keywords in legal_topics.items():
                    score = sum(1 for keyword in keywords if keyword in combined_text)
                    if score > 0:
                        doc_topics[doc_id][topic] = score / len(keywords)
        
        # Create topical relationships
        for doc1_id, topics1 in doc_topics.items():
            for doc2_id, topics2 in doc_topics.items():
                if doc1_id != doc2_id:
                    # Calculate topic similarity
                    common_topics = set(topics1.keys()) & set(topics2.keys())
                    if common_topics:
                        similarity = sum(min(topics1[topic], topics2[topic]) for topic in common_topics)
                        if similarity > 0.3:  # Threshold for meaningful relationship
                            self.relationships.append(LegalRelationship(
                                source_id=doc1_id,
                                source_type="unknown",  # Will be resolved later
                                target_id=doc2_id,
                                target_type="unknown",
                                relationship_type="topical_similarity",
                                strength=min(similarity, 1.0),
                                metadata={"common_topics": list(common_topics)}
                            ))
    
    def _extract_procedural_workflows(self):
        """Extract procedural workflow relationships between rules and instructions."""
        
        # Define procedural sequences
        procedural_flows = {
            "criminal_case_flow": [
                "arrest", "first_appearance", "arraignment", "discovery", 
                "pretrial_motions", "trial", "sentencing", "appeal"
            ],
            "jury_trial_flow": [
                "jury_selection", "opening_statements", "evidence_presentation",
                "closing_arguments", "jury_instructions", "deliberation", "verdict"
            ],
            "motion_practice": [
                "filing", "response", "reply", "hearing", "ruling", "appeal"
            ]
        }
        
        # Find documents in procedural sequences
        for flow_name, steps in procedural_flows.items():
            step_docs = defaultdict(list)
            
            # Map documents to procedural steps
            for doc_type, documents in self.rag_system.documents.items():
                for doc in documents:
                    doc_id = doc.get('doc_id', doc.get('id', ''))
                    content = doc.get('content', '').lower()
                    title = doc.get('title', '').lower()
                    combined_text = f"{title} {content}"
                    
                    for step in steps:
                        if step.replace('_', ' ') in combined_text:
                            step_docs[step].append((doc_id, doc_type))
            
            # Create sequential relationships
            for i, step in enumerate(steps[:-1]):
                next_step = steps[i + 1]
                
                for source_doc, source_type in step_docs[step]:
                    for target_doc, target_type in step_docs[next_step]:
                        self.relationships.append(LegalRelationship(
                            source_id=source_doc,
                            source_type=source_type,
                            target_id=target_doc,
                            target_type=target_type,
                            relationship_type="procedural_sequence",
                            strength=0.7,
                            metadata={"flow": flow_name, "step": step, "next_step": next_step}
                        ))
    
    def _build_legal_concepts(self):
        """Build legal concepts from document content and relationships."""
        
        # Extract concepts from document titles and content
        concept_keywords = defaultdict(list)
        
        for doc_type, documents in self.rag_system.documents.items():
            for doc in documents:
                doc_id = doc.get('doc_id', doc.get('id', ''))
                title = doc.get('title', '')
                
                # Extract key legal terms (simplified approach)
                legal_terms = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', title)
                for term in legal_terms:
                    if len(term.split()) <= 3:  # Limit concept length
                        concept_keywords[term.lower()].append(doc_id)
        
        # Create concept objects
        for concept_name, doc_ids in concept_keywords.items():
            if len(doc_ids) >= 2:  # Only concepts with multiple documents
                concept_id = hashlib.md5(concept_name.encode()).hexdigest()[:8]
                
                # Calculate importance based on document count and relationships
                importance = len(doc_ids) / 10.0  # Base score
                
                # Boost for documents with many relationships
                for doc_id in doc_ids:
                    related_count = sum(1 for rel in self.relationships 
                                      if rel.source_id == doc_id or rel.target_id == doc_id)
                    importance += related_count * 0.1
                
                self.concepts[concept_id] = LegalConcept(
                    concept_id=concept_id,
                    concept_name=concept_name,
                    document_ids=doc_ids,
                    related_concepts=[],  # Will be populated later
                    importance_score=min(importance, 5.0)
                )
    
    def _calculate_relationship_weights(self):
        """Calculate final relationship weights and build document graph."""
        
        # Build adjacency matrix
        for relationship in self.relationships:
            source = relationship.source_id
            target = relationship.target_id
            
            # Combine multiple relationships between same documents
            existing_weight = self.document_graph[source].get(target, 0.0)
            new_weight = existing_weight + relationship.strength
            
            self.document_graph[source][target] = min(new_weight, 3.0)  # Cap at 3.0
            
            # Add reverse relationship with lower weight
            reverse_weight = self.document_graph[target].get(source, 0.0)
            self.document_graph[target][source] = min(reverse_weight + relationship.strength * 0.5, 2.0)
    
    def get_related_documents(self, doc_id: str, max_results: int = 10, 
                            min_strength: float = 0.3) -> List[Tuple[str, float, str]]:
        """Get documents related to a given document with relationship strengths."""
        
        if doc_id not in self.document_graph:
            return []
        
        # Get all related documents with weights
        related = [(target_id, weight, self._get_relationship_type(doc_id, target_id)) 
                  for target_id, weight in self.document_graph[doc_id].items()
                  if weight >= min_strength]
        
        # Sort by strength and return top results
        related.sort(key=lambda x: x[1], reverse=True)
        return related[:max_results]
    
    def _get_relationship_type(self, source_id: str, target_id: str) -> str:
        """Get the primary relationship type between two documents."""
        for rel in self.relationships:
            if rel.source_id == source_id and rel.target_id == target_id:
                return rel.relationship_type
        return "related"
    
    def find_legal_pathway(self, start_doc: str, end_doc: str, max_hops: int = 3) -> List[List[str]]:
        """Find legal reasoning pathways between two documents."""
        
        def dfs_path(current: str, target: str, path: List[str], visited: Set[str], 
                    max_depth: int) -> List[List[str]]:
            if max_depth == 0 or current in visited:
                return []
            
            if current == target:
                return [path + [current]]
            
            visited.add(current)
            paths = []
            
            for next_doc, weight, _ in self.get_related_documents(current, max_results=5):
                if weight > 0.5:  # Only follow strong relationships
                    sub_paths = dfs_path(next_doc, target, path + [current], 
                                       visited.copy(), max_depth - 1)
                    paths.extend(sub_paths)
            
            return paths
        
        pathways = dfs_path(start_doc, end_doc, [], set(), max_hops)
        return sorted(pathways, key=len)[:5]  # Return top 5 shortest paths
    
    def get_concept_network(self, concept_name: str) -> Dict[str, Any]:
        """Get network of documents and relationships for a legal concept."""
        
        matching_concepts = [concept for concept in self.concepts.values() 
                           if concept_name.lower() in concept.concept_name.lower()]
        
        if not matching_concepts:
            return {"error": f"No concepts found matching '{concept_name}'"}
        
        concept = max(matching_concepts, key=lambda c: c.importance_score)
        
        # Get all documents in this concept
        concept_docs = concept.document_ids
        
        # Get relationships between concept documents
        internal_relationships = []
        for rel in self.relationships:
            if rel.source_id in concept_docs and rel.target_id in concept_docs:
                internal_relationships.append({
                    "source": rel.source_id,
                    "target": rel.target_id,
                    "type": rel.relationship_type,
                    "strength": rel.strength
                })
        
        # Get external connections
        external_connections = defaultdict(list)
        for doc_id in concept_docs:
            related = self.get_related_documents(doc_id, max_results=3, min_strength=0.5)
            for rel_id, strength, rel_type in related:
                if rel_id not in concept_docs:
                    external_connections[rel_id].append({
                        "source_doc": doc_id,
                        "strength": strength,
                        "type": rel_type
                    })
        
        return {
            "concept": asdict(concept),
            "document_count": len(concept_docs),
            "internal_relationships": internal_relationships,
            "external_connections": dict(external_connections),
            "network_density": len(internal_relationships) / max(len(concept_docs) * (len(concept_docs) - 1), 1)
        }
    
    def export_knowledge_graph(self, output_dir: Path):
        """Export knowledge graph data for external analysis tools."""
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Export relationships
        relationships_file = output_dir / "relationships.jsonl"
        with open(relationships_file, 'w') as f:
            for rel in self.relationships:
                f.write(json.dumps(asdict(rel)) + '\n')
        
        # Export concepts
        concepts_file = output_dir / "concepts.json"
        with open(concepts_file, 'w') as f:
            json.dump({k: asdict(v) for k, v in self.concepts.items()}, f, indent=2)
        
        # Export document graph (adjacency list)
        graph_file = output_dir / "document_graph.json"
        with open(graph_file, 'w') as f:
            json.dump(dict(self.document_graph), f, indent=2)
        
        # Export summary statistics
        stats = {
            "total_relationships": len(self.relationships),
            "total_concepts": len(self.concepts),
            "total_documents": len(self.document_graph),
            "relationship_types": list(set(rel.relationship_type for rel in self.relationships)),
            "average_connections_per_document": sum(len(connections) 
                                                   for connections in self.document_graph.values()) / max(len(self.document_graph), 1),
            "strongest_relationships": sorted(
                [(rel.source_id, rel.target_id, rel.relationship_type, rel.strength) 
                 for rel in self.relationships], 
                key=lambda x: x[3], reverse=True
            )[:10]
        }
        
        stats_file = output_dir / "graph_statistics.json"
        with open(stats_file, 'w') as f:
            json.dump(stats, f, indent=2)
        
        print(f"✓ Knowledge graph exported to {output_dir}")
        print(f"  {len(self.relationships)} relationships")
        print(f"  {len(self.concepts)} concepts")
        print(f"  {len(self.document_graph)} connected documents")


def main():
    """Demo the legal knowledge graph."""
    print("🕸️  Legal Knowledge Graph Builder")
    print("=" * 50)
    
    # Build knowledge graph
    kg = LegalKnowledgeGraph()
    
    # Demo relationship discovery
    print(f"\n🔗 Sample Document Relationships:")
    sample_docs = list(kg.document_graph.keys())[:3]
    
    for doc_id in sample_docs:
        related = kg.get_related_documents(doc_id, max_results=3)
        print(f"\n{doc_id}:")
        for rel_id, strength, rel_type in related:
            print(f"  → {rel_id} ({rel_type}, {strength:.2f})")
    
    # Demo concept network
    print(f"\n📚 Legal Concept Networks:")
    concept_names = ["motion", "evidence", "jury"]
    
    for concept in concept_names:
        network = kg.get_concept_network(concept)
        if "error" not in network:
            print(f"\n'{concept}' concept:")
            print(f"  Documents: {network['document_count']}")
            print(f"  Internal relationships: {len(network['internal_relationships'])}")
            print(f"  External connections: {len(network['external_connections'])}")
            print(f"  Network density: {network['network_density']:.3f}")
    
    # Export knowledge graph
    export_dir = Path("data/knowledge_graph")
    kg.export_knowledge_graph(export_dir)
    
    print(f"\n✅ Knowledge graph analysis complete!")


if __name__ == "__main__":
    main()