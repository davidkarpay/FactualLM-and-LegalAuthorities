#!/usr/bin/env python3
"""
Legal RAG Interface for LLM Integration

Provides structured interfaces for:
1. RAG (Retrieval-Augmented Generation) context preparation
2. Meta-prompts for legal reasoning chains
3. Fine-tuning dataset generation for legal LLMs (like SaulLM)
4. Legal precedence and citation analysis

Designed for integration with legal-focused LLMs and general-purpose models.
"""

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple, Union
import re

from unified_legal_rag import UnifiedLegalRAG, SearchResult


@dataclass
class LegalReasoning:
    """Structure for legal reasoning chain."""
    query: str
    legal_framework: List[str]  # Applicable statutes/rules
    precedent_analysis: List[str]  # Relevant case law
    reasoning_steps: List[str]  # Step-by-step legal analysis
    conclusion: str
    confidence: float
    sources: List[Dict[str, Any]]


@dataclass
class RAGPrompt:
    """Structure for RAG-enhanced prompts."""
    user_query: str
    context_documents: List[Dict[str, Any]]
    legal_framework: List[str]
    meta_instructions: str
    reasoning_template: str
    expected_format: str


class LegalRAGInterface:
    """Interface layer for legal RAG system integration with LLMs."""
    
    def __init__(self, data_dir: Path = Path("data")):
        self.rag_system = UnifiedLegalRAG(data_dir)
        self.legal_templates = self._load_legal_templates()
        
    def _load_legal_templates(self) -> Dict[str, str]:
        """Load legal reasoning templates for different query types."""
        return {
            "criminal_procedure": """
You are a Florida criminal law expert. Analyze the query using this framework:

1. **Legal Framework**: Identify applicable statutes, rules, and constitutional provisions
2. **Procedural Requirements**: Determine mandatory steps and timing requirements  
3. **Case Law Application**: Apply relevant precedents and interpretative guidance
4. **Practical Considerations**: Address common issues and best practices
5. **Conclusion**: Provide clear, actionable guidance

Focus on Florida-specific law and procedure. Cite specific rule numbers and statutory sections.
            """,
            
            "jury_instruction": """
You are a Florida trial court expert. For jury instruction queries:

1. **Instruction Analysis**: Identify the correct standard instruction number and text
2. **Element Breakdown**: List required elements that must be proven
3. **Burden of Proof**: Specify applicable burden and standard
4. **Related Instructions**: Identify complementary or alternative instructions
5. **Practice Notes**: Include timing, modification, and objection considerations

Reference specific Florida Standard Criminal Jury Instructions.
            """,
            
            "constitutional_analysis": """
You are a constitutional law expert focusing on Florida and federal constitutional issues:

1. **Constitutional Provisions**: Identify applicable constitutional text
2. **Level of Scrutiny**: Determine appropriate constitutional test
3. **Precedent Analysis**: Apply controlling case law and interpretive principles
4. **Balancing Test**: Weigh competing constitutional interests
5. **Conclusion**: Provide constitutional analysis and likely outcomes

Consider both Florida Constitution and U.S. Constitution provisions.
            """,
            
            "statutory_interpretation": """
You are a Florida statutory interpretation expert. Analyze using this methodology:

1. **Plain Language**: Start with ordinary meaning of statutory text
2. **Legislative Intent**: Consider legislative history and purpose
3. **Contextual Analysis**: Examine statute within broader statutory scheme
4. **Case Law Interpretation**: Apply judicial interpretations and clarifications
5. **Policy Considerations**: Address practical implications and public policy

Follow Florida's statutory interpretation principles and cite relevant authority.
            """
        }
    
    def generate_rag_prompt(self, user_query: str, query_type: str = "general", 
                           max_context_docs: int = 5) -> RAGPrompt:
        """Generate a complete RAG prompt for LLM integration."""
        
        # Get relevant context from legal documents
        rag_context = self.rag_system.get_rag_context(user_query, max_context_docs)
        
        # Determine query type if not specified
        if query_type == "general":
            query_type = self._classify_query_type(user_query)
        
        # Get appropriate legal framework
        legal_framework = self._extract_legal_framework(rag_context["context_documents"])
        
        # Select reasoning template
        meta_instructions = self.legal_templates.get(query_type, self.legal_templates["statutory_interpretation"])
        
        # Create reasoning template with placeholders
        reasoning_template = """
Based on the provided legal context, please analyze the following query:

**Query**: {query}

**Available Legal Authority**:
{legal_context}

**Analysis Framework**:
{meta_instructions}

Please provide a comprehensive legal analysis following the specified framework.
        """
        
        # Format expected response structure
        expected_format = """
Please structure your response as follows:

1. **Legal Framework**: [Applicable laws and rules]
2. **Analysis**: [Step-by-step legal reasoning]
3. **Conclusion**: [Clear answer with confidence level]
4. **Sources**: [Citations to specific legal authority]
5. **Practice Notes**: [Practical considerations for implementation]
        """
        
        return RAGPrompt(
            user_query=user_query,
            context_documents=rag_context["context_documents"],
            legal_framework=legal_framework,
            meta_instructions=meta_instructions,
            reasoning_template=reasoning_template,
            expected_format=expected_format
        )
    
    def _classify_query_type(self, query: str) -> str:
        """Classify the type of legal query to select appropriate template."""
        query_lower = query.lower()
        
        # Criminal procedure indicators
        criminal_indicators = [
            "motion", "discovery", "pretrial", "arraignment", "plea", "sentencing",
            "trial", "jury selection", "evidence", "search", "seizure", "arrest",
            "miranda", "probable cause", "warrant", "suppression"
        ]
        
        # Jury instruction indicators
        jury_indicators = [
            "jury instruction", "instruction", "elements", "burden", "proof",
            "verdict", "deliberation", "charge", "standard instruction"
        ]
        
        # Constitutional indicators
        constitutional_indicators = [
            "constitutional", "first amendment", "fourth amendment", "fifth amendment",
            "sixth amendment", "eighth amendment", "fourteenth amendment", "due process",
            "equal protection", "free speech", "religion", "cruel unusual"
        ]
        
        # Check patterns
        if any(indicator in query_lower for indicator in criminal_indicators):
            return "criminal_procedure"
        elif any(indicator in query_lower for indicator in jury_indicators):
            return "jury_instruction"
        elif any(indicator in query_lower for indicator in constitutional_indicators):
            return "constitutional_analysis"
        else:
            return "statutory_interpretation"
    
    def _extract_legal_framework(self, context_docs: List[Dict[str, Any]]) -> List[str]:
        """Extract legal framework from context documents."""
        framework = []
        
        for doc in context_docs:
            doc_type = doc.get("type", "")
            title = doc.get("title", "")
            
            if doc_type == "statute":
                # Extract statute number
                statute_match = re.search(r'(\d+\.\d+)', title)
                if statute_match:
                    framework.append(f"Florida Statute §{statute_match.group(1)}")
                else:
                    framework.append(f"Florida Statute: {title}")
                    
            elif doc_type == "criminal_rule":
                # Extract rule number
                rule_match = re.search(r'Rule (\d+\.\d+)', title)
                if rule_match:
                    framework.append(f"Florida Rule of Criminal Procedure {rule_match.group(1)}")
                else:
                    framework.append(f"Florida Rules of Criminal Procedure: {title}")
                    
            elif doc_type == "jury_instruction":
                # Extract instruction number
                inst_match = re.search(r'Instruction (\d+\.\d+)', title)
                if inst_match:
                    framework.append(f"Florida Standard Criminal Jury Instruction {inst_match.group(1)}")
                else:
                    framework.append(f"Florida Criminal Jury Instruction: {title}")
                    
            elif doc_type == "opinion":
                framework.append(f"Case Law: {title}")
        
        return list(set(framework))  # Remove duplicates
    
    def create_fine_tuning_example(self, query: str, response: str = None) -> Dict[str, Any]:
        """Create training example for legal LLM fine-tuning (SaulLM format)."""
        
        # Generate RAG prompt
        rag_prompt = self.generate_rag_prompt(query)
        
        # Format context for training
        context_text = ""
        for i, doc in enumerate(rag_prompt.context_documents, 1):
            context_text += f"[Document {i}] {doc['title']}\n{doc['content'][:500]}...\n\n"
        
        # Create training example
        training_example = {
            "instruction": rag_prompt.meta_instructions.strip(),
            "input": f"Query: {query}\n\nLegal Context:\n{context_text}",
            "output": response or "[Response would be generated by expert legal analysis]",
            "metadata": {
                "query_type": self._classify_query_type(query),
                "legal_framework": rag_prompt.legal_framework,
                "document_types": [doc["type"] for doc in rag_prompt.context_documents],
                "created_at": datetime.now().isoformat()
            }
        }
        
        return training_example
    
    def generate_legal_reasoning_chain(self, query: str) -> LegalReasoning:
        """Generate structured legal reasoning chain for complex analysis."""
        
        # Get comprehensive context
        rag_context = self.rag_system.get_rag_context(query, max_context_docs=7)
        
        # Extract legal framework
        legal_framework = self._extract_legal_framework(rag_context["context_documents"])
        
        # Build reasoning steps (template for LLM completion)
        reasoning_steps = [
            "1. Identify the core legal question and relevant jurisdiction (Florida)",
            "2. Analyze applicable statutory provisions and their requirements",
            "3. Review relevant procedural rules and their application",
            "4. Consider controlling case law and precedential value",
            "5. Apply legal standards to the specific factual context",
            "6. Address potential counterarguments and alternative interpretations",
            "7. Synthesize analysis into a coherent legal conclusion"
        ]
        
        # Extract precedent references
        precedent_analysis = []
        for doc in rag_context["context_documents"]:
            if doc["type"] == "opinion":
                precedent_analysis.append(f"Case: {doc['title']}")
        
        # Calculate confidence based on available authority
        confidence = self._calculate_confidence(rag_context["context_documents"], legal_framework)
        
        return LegalReasoning(
            query=query,
            legal_framework=legal_framework,
            precedent_analysis=precedent_analysis,
            reasoning_steps=reasoning_steps,
            conclusion="[To be completed by LLM analysis]",
            confidence=confidence,
            sources=[
                {
                    "id": doc["id"],
                    "type": doc["type"],
                    "title": doc["title"],
                    "relevance_score": doc["score"]
                }
                for doc in rag_context["context_documents"]
            ]
        )
    
    def _calculate_confidence(self, context_docs: List[Dict], legal_framework: List[str]) -> float:
        """Calculate confidence score based on available legal authority."""
        base_confidence = 0.5
        
        # Boost confidence based on document types and relevance
        for doc in context_docs:
            if doc["score"] > 2.0:  # High relevance match
                if doc["type"] == "statute":
                    base_confidence += 0.15
                elif doc["type"] == "criminal_rule":
                    base_confidence += 0.12
                elif doc["type"] == "opinion":
                    base_confidence += 0.10
                elif doc["type"] == "jury_instruction":
                    base_confidence += 0.08
        
        # Boost for comprehensive legal framework
        if len(legal_framework) >= 3:
            base_confidence += 0.1
        
        return min(base_confidence, 0.95)  # Cap at 95%
    
    def create_meta_prompt_suite(self) -> Dict[str, str]:
        """Create comprehensive meta-prompts for legal AI integration."""
        
        return {
            "rag_legal_analyst": """
You are an expert Florida legal analyst with access to comprehensive legal databases. Your role is to provide accurate, well-reasoned legal analysis based on current Florida law.

When responding to queries:
1. Use ONLY the provided legal context documents
2. Cite specific statutory sections, rule numbers, and case names
3. Distinguish between mandatory requirements and best practices
4. Address practical implications and common pitfalls
5. Indicate confidence level and limitations of your analysis

Format responses with clear legal reasoning and specific citations.
            """,
            
            "legal_research_assistant": """
You are a legal research assistant specializing in Florida law. Your task is to analyze legal questions using provided authority and generate comprehensive research guidance.

Research methodology:
1. Identify controlling legal authority
2. Analyze statutory language and judicial interpretations
3. Consider procedural requirements and deadlines
4. Flag potential issues and alternative approaches
5. Provide practical next steps and recommendations

Always cite specific legal authority and explain reasoning clearly.
            """,
            
            "criminal_defense_advisor": """
You are a Florida criminal defense specialist. Analyze queries from a defense perspective while remaining objective about legal requirements.

Analysis framework:
1. Identify potential defenses and mitigation strategies
2. Review procedural protections and constitutional rights
3. Consider plea negotiations and sentencing factors
4. Address client counseling and ethical considerations
5. Highlight time-sensitive deadlines and requirements

Provide practical guidance while emphasizing the need for individualized legal advice.
            """,
            
            "prosecution_legal_advisor": """
You are a Florida prosecution legal advisor. Analyze queries from a prosecutorial perspective while maintaining fairness and legal accuracy.

Analytical approach:
1. Assess strength of legal case and evidentiary requirements
2. Review charging options and sentencing guidelines
3. Consider victim rights and public safety factors
4. Address ethical obligations and disclosure requirements
5. Evaluate plea negotiation strategies and alternatives

Provide balanced analysis focused on justice and legal compliance.
            """
        }
    
    def export_fine_tuning_dataset(self, output_file: Path, sample_queries: List[str] = None):
        """Export fine-tuning dataset for legal LLM training."""
        
        if sample_queries is None:
            sample_queries = [
                "What are the requirements for a motion to suppress evidence?",
                "When must Miranda warnings be given to a suspect?",
                "What are the elements of a valid search warrant?",
                "How should a jury be instructed on reasonable doubt?",
                "What are the time limits for filing pretrial motions?",
                "When can a defendant represent themselves in court?",
                "What constitutes probable cause for an arrest?",
                "How are plea negotiations typically conducted?",
                "What are the requirements for victim impact statements?",
                "When can evidence be excluded under the exclusionary rule?"
            ]
        
        training_data = []
        
        for query in sample_queries:
            example = self.create_fine_tuning_example(query)
            training_data.append(example)
        
        # Export as JSONL for training
        with open(output_file, 'w') as f:
            for example in training_data:
                f.write(json.dumps(example) + '\n')
        
        print(f"✓ Exported {len(training_data)} fine-tuning examples to {output_file}")
        
        return training_data
    
    def get_system_capabilities(self) -> Dict[str, Any]:
        """Get comprehensive system capabilities for LLM integration."""
        
        rag_status = self.rag_system.get_system_status()
        
        return {
            "rag_system": rag_status,
            "legal_templates": list(self.legal_templates.keys()),
            "meta_prompts": list(self.create_meta_prompt_suite().keys()),
            "query_classification": [
                "criminal_procedure",
                "jury_instruction", 
                "constitutional_analysis",
                "statutory_interpretation"
            ],
            "reasoning_capabilities": [
                "legal_framework_extraction",
                "precedent_analysis",
                "confidence_scoring",
                "cross_reference_mapping",
                "fine_tuning_data_generation"
            ],
            "supported_integrations": [
                "RAG (Retrieval-Augmented Generation)",
                "Meta-prompting for legal reasoning",
                "Fine-tuning dataset generation",
                "Legal precedence analysis",
                "Citation and cross-reference mapping"
            ]
        }


def main():
    """Demo the legal RAG interface for LLM integration."""
    print("🤖 Legal RAG Interface for LLM Integration")
    print("=" * 50)
    
    # Initialize the interface
    rag_interface = LegalRAGInterface()
    
    # Show system capabilities
    capabilities = rag_interface.get_system_capabilities()
    print(f"📊 System Capabilities:")
    print(f"  Total documents: {capabilities['rag_system']['total_documents']}")
    print(f"  Legal templates: {len(capabilities['legal_templates'])}")
    print(f"  Meta-prompts: {len(capabilities['meta_prompts'])}")
    
    # Demo query analysis
    demo_query = "What are the requirements for filing a motion to suppress evidence based on an illegal search?"
    
    print(f"\n🔍 Demo Query: '{demo_query}'")
    
    # Generate RAG prompt
    rag_prompt = rag_interface.generate_rag_prompt(demo_query)
    print(f"\n📝 RAG Prompt Generated:")
    print(f"  Query type: {rag_interface._classify_query_type(demo_query)}")
    print(f"  Context documents: {len(rag_prompt.context_documents)}")
    print(f"  Legal framework: {len(rag_prompt.legal_framework)}")
    
    for framework in rag_prompt.legal_framework[:3]:
        print(f"    - {framework}")
    
    # Generate reasoning chain
    reasoning = rag_interface.generate_legal_reasoning_chain(demo_query)
    print(f"\n🧠 Legal Reasoning Chain:")
    print(f"  Confidence: {reasoning.confidence:.2%}")
    print(f"  Legal framework: {len(reasoning.legal_framework)} authorities")
    print(f"  Sources: {len(reasoning.sources)} documents")
    
    # Demo fine-tuning example
    training_example = rag_interface.create_fine_tuning_example(demo_query)
    print(f"\n📚 Fine-tuning Example:")
    print(f"  Query type: {training_example['metadata']['query_type']}")
    print(f"  Input length: {len(training_example['input'])} chars")
    print(f"  Legal framework: {len(training_example['metadata']['legal_framework'])} items")
    
    print(f"\n✅ Ready for LLM integration!")
    print(f"   • RAG context generation ✓")
    print(f"   • Meta-prompting ✓") 
    print(f"   • Fine-tuning data export ✓")
    print(f"   • Legal reasoning chains ✓")


if __name__ == "__main__":
    main()