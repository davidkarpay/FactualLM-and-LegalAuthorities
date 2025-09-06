#!/usr/bin/env python3
"""
Unified Case Manager - Integration layer between Legal Authorities and FactualLM

This module provides the core integration between:
- Legal Authorities database (law, precedents, statutes)
- FactualLM (case-specific facts, documents, timeline)

Key features:
1. Unified case creation that sets up both legal research and factual investigation
2. Cross-system analysis that correlates legal requirements with available facts
3. Gap analysis to identify missing facts needed to prove legal elements
4. Intelligent investigation prioritization based on legal theory
"""

import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from enum import Enum

# Import existing Legal Authorities components
from unified_legal_search import ComprehensiveLegalSearchEngine
from complete_legal_ai_system import CompleteLegalAISystem
from legal_rag_interface import LegalRAGInterface

# Import FactualLM components
sys.path.append(str(Path(__file__).parent / "../factuallm-integration/src"))
from generators.case_configurator import CaseConfigurator
from validators.case_validator import CaseValidator

logger = logging.getLogger(__name__)


class CaseType(str, Enum):
    """Types of legal cases."""
    CRIMINAL = "criminal"
    CIVIL = "civil" 
    FAMILY = "family"
    IMMIGRATION = "immigration"


class InvestigationPriority(str, Enum):
    """Priority levels for factual investigations."""
    CRITICAL = "critical"  # Needed to prove/disprove essential element
    HIGH = "high"         # Strongly supports legal theory
    MEDIUM = "medium"     # Helpful but not essential
    LOW = "low"          # Background/context


@dataclass
class LegalElement:
    """Represents a legal element that must be proven."""
    element_id: str
    name: str
    description: str
    statute_reference: str
    required_facts: List[str]
    available_facts: List[str]
    fact_strength: float  # 0.0 to 1.0
    investigation_needs: List[str]
    priority: InvestigationPriority


@dataclass
class CaseTheory:
    """Represents a legal theory for the case."""
    theory_id: str
    name: str
    description: str
    elements: List[LegalElement]
    strength_score: float  # Overall theory strength
    required_investigations: List[str]
    supporting_authorities: List[str]


@dataclass
class UnifiedCase:
    """Unified case structure combining legal and factual components."""
    # Basic case info
    case_number: str
    case_name: str
    client_name: str
    case_type: CaseType
    
    # Legal components
    charges: List[str]
    legal_theories: List[CaseTheory]
    relevant_authorities: List[Dict[str, Any]]
    constitutional_issues: List[str]
    
    # Factual components  
    facts_summary: str
    evidence_items: List[Dict[str, Any]]
    witness_list: List[Dict[str, Any]]
    timeline: List[Dict[str, Any]]
    
    # Integration metadata
    created_date: datetime
    last_updated: datetime
    factuallm_path: Optional[Path]
    legal_db_references: List[str]
    
    # Analysis results
    case_strength: float
    investigation_priorities: List[str]
    legal_gaps: List[str]
    factual_gaps: List[str]


class UnifiedCaseManager:
    """Main class for managing integrated legal and factual case analysis."""
    
    def __init__(self, legal_data_dir: Path = Path("data")):
        """Initialize the unified case manager."""
        self.legal_data_dir = Path(legal_data_dir)
        self.cases_dir = Path("cases")
        self.cases_dir.mkdir(exist_ok=True)
        
        # Initialize Legal Authorities components
        logger.info("Initializing Legal Authorities system...")
        self.legal_search = ComprehensiveLegalSearchEngine()
        self.legal_ai = CompleteLegalAISystem(legal_data_dir)
        self.legal_rag = LegalRAGInterface(legal_data_dir)
        
        # Initialize FactualLM components  
        logger.info("Initializing FactualLM integration...")
        self.case_configurator = CaseConfigurator()
        self.case_validator = CaseValidator()
        
        # Load legal authorities data
        self._load_legal_data()
        
        logger.info("Unified Case Manager initialized successfully")
    
    def _load_legal_data(self):
        """Load legal authorities data for case analysis."""
        try:
            # Load the comprehensive legal search data
            instructions_file = self.legal_data_dir / "jury_instructions" / "parsed_instructions.json"
            criminal_rules_file = self.legal_data_dir / "criminal_procedure_rules" / "parsed_rules.json" 
            relationships_file = self.legal_data_dir / "relationships" / "legal_relationships.json"
            
            if all(f.exists() for f in [instructions_file, criminal_rules_file, relationships_file]):
                self.legal_search.load_all_sources(
                    instructions_file,
                    criminal_rules_file, 
                    relationships_file
                )
                logger.info("Legal authorities data loaded successfully")
            else:
                logger.warning("Some legal data files not found, continuing with available data")
                
        except Exception as e:
            logger.error(f"Error loading legal data: {e}")
    
    def create_unified_case(self, case_data: Dict[str, Any]) -> UnifiedCase:
        """Create a new unified case with both legal and factual components."""
        logger.info(f"Creating unified case: {case_data['case_name']}")
        
        # Extract basic case information
        case_number = case_data["case_number"]
        case_name = case_data["case_name"]
        client_name = case_data["client_name"]
        case_type = CaseType(case_data.get("case_type", "criminal"))
        charges = case_data.get("charges", [])
        facts_summary = case_data.get("facts_summary", "")
        
        # Step 1: Legal Analysis - Identify relevant authorities and elements
        legal_analysis = self._analyze_legal_requirements(charges, facts_summary)
        
        # Step 2: Create FactualLM case structure
        factuallm_path = self._create_factuallm_case(case_data, legal_analysis)
        
        # Step 3: Cross-analysis between legal requirements and available facts
        case_theories = self._develop_case_theories(charges, facts_summary, legal_analysis)
        
        # Step 4: Generate investigation priorities based on legal needs
        investigation_priorities = self._prioritize_investigations(case_theories)
        
        # Step 5: Identify gaps in legal and factual support
        legal_gaps, factual_gaps = self._identify_gaps(case_theories, case_data)
        
        # Create unified case object
        unified_case = UnifiedCase(
            case_number=case_number,
            case_name=case_name,
            client_name=client_name,
            case_type=case_type,
            charges=charges,
            legal_theories=case_theories,
            relevant_authorities=legal_analysis.get("authorities", []),
            constitutional_issues=legal_analysis.get("constitutional_issues", []),
            facts_summary=facts_summary,
            evidence_items=case_data.get("evidence_items", []),
            witness_list=case_data.get("witness_list", []),
            timeline=case_data.get("timeline", []),
            created_date=datetime.now(),
            last_updated=datetime.now(),
            factuallm_path=factuallm_path,
            legal_db_references=legal_analysis.get("references", []),
            case_strength=self._calculate_case_strength(case_theories),
            investigation_priorities=investigation_priorities,
            legal_gaps=legal_gaps,
            factual_gaps=factual_gaps
        )
        
        # Save case to disk
        self._save_case(unified_case)
        
        logger.info(f"Unified case created successfully: {case_number}")
        return unified_case
    
    def _analyze_legal_requirements(self, charges: List[str], facts: str) -> Dict[str, Any]:
        """Analyze legal requirements for the given charges."""
        logger.info(f"Analyzing legal requirements for {len(charges)} charges")
        
        analysis = {
            "authorities": [],
            "constitutional_issues": [],
            "references": [],
            "elements": {}
        }
        
        for charge in charges:
            # Search for relevant authorities
            search_results = self.legal_search.search_all_sources(
                query=charge,
                max_results=10
            )
            
            analysis["authorities"].extend(search_results.get("results", []))
            
            # Use RAG to get detailed legal analysis
            rag_response = self.legal_rag.analyze_legal_issue(
                issue=charge,
                facts=facts,
                max_context=5
            )
            
            if rag_response.get("success"):
                analysis["elements"][charge] = rag_response.get("analysis", {})
        
        # Identify constitutional issues
        constitutional_keywords = [
            "search", "seizure", "miranda", "due process", "equal protection",
            "cruel unusual", "speedy trial", "jury trial", "confrontation"
        ]
        
        for keyword in constitutional_keywords:
            if keyword in facts.lower():
                analysis["constitutional_issues"].append(keyword)
        
        return analysis
    
    def _create_factuallm_case(self, case_data: Dict[str, Any], legal_analysis: Dict[str, Any]) -> Path:
        """Create FactualLM case structure with legal context."""
        logger.info("Creating FactualLM case structure")
        
        case_number = case_data["case_number"]
        output_dir = self.cases_dir / case_number / "factuallm"
        
        # Prepare enhanced case data with legal context
        enhanced_case_data = case_data.copy()
        enhanced_case_data.update({
            "legal_authorities": legal_analysis.get("authorities", []),
            "constitutional_issues": legal_analysis.get("constitutional_issues", []),
            "investigation_focus": self._extract_investigation_focus(legal_analysis)
        })
        
        try:
            # Deploy FactualLM case
            case_config = self.case_configurator.deploy_case(enhanced_case_data, output_dir)
            logger.info(f"FactualLM case created at: {output_dir}")
            return output_dir
            
        except Exception as e:
            logger.error(f"Error creating FactualLM case: {e}")
            return None
    
    def _extract_investigation_focus(self, legal_analysis: Dict[str, Any]) -> List[str]:
        """Extract key areas that need factual investigation."""
        focus_areas = []
        
        # Extract from authorities
        for authority in legal_analysis.get("authorities", []):
            if "element" in authority.get("title", "").lower():
                focus_areas.append(authority["title"])
        
        # Add constitutional issue investigations
        for issue in legal_analysis.get("constitutional_issues", []):
            focus_areas.append(f"Constitutional analysis: {issue}")
        
        return focus_areas
    
    def _develop_case_theories(self, charges: List[str], facts: str, legal_analysis: Dict[str, Any]) -> List[CaseTheory]:
        """Develop case theories based on legal requirements and available facts."""
        logger.info("Developing case theories")
        
        theories = []
        
        for charge in charges:
            # Primary defense theory - challenge elements
            elements = self._identify_charge_elements(charge, legal_analysis)
            
            challenge_theory = CaseTheory(
                theory_id=f"challenge_{charge.lower().replace(' ', '_')}",
                name=f"Challenge {charge} Elements",
                description=f"Challenge the prosecution's ability to prove all elements of {charge}",
                elements=elements,
                strength_score=self._assess_theory_strength(elements),
                required_investigations=self._identify_required_investigations(elements),
                supporting_authorities=[auth["id"] for auth in legal_analysis.get("authorities", [])[:3]]
            )
            
            theories.append(challenge_theory)
        
        # Constitutional theory if applicable
        if legal_analysis.get("constitutional_issues"):
            const_theory = CaseTheory(
                theory_id="constitutional_violations",
                name="Constitutional Violations",
                description="Challenge based on constitutional violations",
                elements=[],  # Would be populated with constitutional elements
                strength_score=0.7,  # Placeholder
                required_investigations=["Constitutional violation documentation", "Procedural review"],
                supporting_authorities=[]
            )
            theories.append(const_theory)
        
        return theories
    
    def _identify_charge_elements(self, charge: str, legal_analysis: Dict[str, Any]) -> List[LegalElement]:
        """Identify the legal elements for a specific charge."""
        elements = []
        
        # This is a simplified example - in practice would use more sophisticated analysis
        if "possession" in charge.lower():
            elements.extend([
                LegalElement(
                    element_id="knowing_possession",
                    name="Knowing Possession",
                    description="Defendant knowingly possessed the substance",
                    statute_reference="Fla. Stat. § XXX.XXX",
                    required_facts=["Actual or constructive possession", "Knowledge of substance"],
                    available_facts=[],  # Would be filled from case facts
                    fact_strength=0.0,
                    investigation_needs=["Search circumstances", "Defendant statements"],
                    priority=InvestigationPriority.CRITICAL
                ),
                LegalElement(
                    element_id="controlled_substance", 
                    name="Controlled Substance",
                    description="Substance is controlled under Florida law",
                    statute_reference="Fla. Stat. § 893.03",
                    required_facts=["Lab analysis", "Chain of custody"],
                    available_facts=[],
                    fact_strength=0.0,
                    investigation_needs=["Lab report review", "Chain of custody analysis"],
                    priority=InvestigationPriority.HIGH
                )
            ])
        
        return elements
    
    def _assess_theory_strength(self, elements: List[LegalElement]) -> float:
        """Assess the overall strength of a case theory."""
        if not elements:
            return 0.0
        
        total_strength = sum(element.fact_strength for element in elements)
        return total_strength / len(elements)
    
    def _identify_required_investigations(self, elements: List[LegalElement]) -> List[str]:
        """Identify investigations required for case elements."""
        investigations = []
        for element in elements:
            investigations.extend(element.investigation_needs)
        return list(set(investigations))  # Remove duplicates
    
    def _prioritize_investigations(self, theories: List[CaseTheory]) -> List[str]:
        """Prioritize investigations based on legal theories."""
        priority_map = {
            InvestigationPriority.CRITICAL: 4,
            InvestigationPriority.HIGH: 3, 
            InvestigationPriority.MEDIUM: 2,
            InvestigationPriority.LOW: 1
        }
        
        investigations = {}
        
        for theory in theories:
            for element in theory.elements:
                for investigation in element.investigation_needs:
                    current_priority = investigations.get(investigation, 0)
                    new_priority = priority_map[element.priority]
                    investigations[investigation] = max(current_priority, new_priority)
        
        # Sort by priority
        sorted_investigations = sorted(
            investigations.items(), 
            key=lambda x: x[1], 
            reverse=True
        )
        
        return [inv[0] for inv in sorted_investigations]
    
    def _identify_gaps(self, theories: List[CaseTheory], case_data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
        """Identify gaps in legal and factual support."""
        legal_gaps = []
        factual_gaps = []
        
        for theory in theories:
            for element in theory.elements:
                # Check for factual gaps
                if element.fact_strength < 0.5:
                    factual_gaps.extend(element.investigation_needs)
                
                # Check for legal gaps (missing authorities, precedents)
                if not element.statute_reference or element.statute_reference == "":
                    legal_gaps.append(f"Missing statutory authority for {element.name}")
        
        return list(set(legal_gaps)), list(set(factual_gaps))
    
    def _calculate_case_strength(self, theories: List[CaseTheory]) -> float:
        """Calculate overall case strength."""
        if not theories:
            return 0.0
        
        total_strength = sum(theory.strength_score for theory in theories)
        return total_strength / len(theories)
    
    def _save_case(self, case: UnifiedCase):
        """Save unified case to disk."""
        case_dir = self.cases_dir / case.case_number
        case_dir.mkdir(exist_ok=True)
        
        case_file = case_dir / "unified_case.json"
        
        # Convert case to JSON-serializable format
        case_dict = asdict(case)
        case_dict["created_date"] = case.created_date.isoformat()
        case_dict["last_updated"] = case.last_updated.isoformat()
        case_dict["factuallm_path"] = str(case.factuallm_path) if case.factuallm_path else None
        
        with open(case_file, 'w', encoding='utf-8') as f:
            json.dump(case_dict, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Case saved to: {case_file}")
    
    def load_case(self, case_number: str) -> Optional[UnifiedCase]:
        """Load a unified case from disk."""
        case_file = self.cases_dir / case_number / "unified_case.json"
        
        if not case_file.exists():
            logger.error(f"Case file not found: {case_file}")
            return None
        
        try:
            with open(case_file, 'r', encoding='utf-8') as f:
                case_dict = json.load(f)
            
            # Convert back to UnifiedCase object
            case_dict["created_date"] = datetime.fromisoformat(case_dict["created_date"])
            case_dict["last_updated"] = datetime.fromisoformat(case_dict["last_updated"])
            case_dict["factuallm_path"] = Path(case_dict["factuallm_path"]) if case_dict["factuallm_path"] else None
            case_dict["case_type"] = CaseType(case_dict["case_type"])
            
            # Reconstruct complex objects
            case_dict["legal_theories"] = [
                CaseTheory(**theory) for theory in case_dict["legal_theories"]
            ]
            
            return UnifiedCase(**case_dict)
            
        except Exception as e:
            logger.error(f"Error loading case: {e}")
            return None
    
    def update_case_facts(self, case_number: str, new_facts: Dict[str, Any]) -> bool:
        """Update case with new factual information."""
        case = self.load_case(case_number)
        if not case:
            return False
        
        # Update facts
        case.facts_summary += f"\n\nUpdate: {new_facts.get('summary', '')}"
        case.evidence_items.extend(new_facts.get('evidence', []))
        case.witness_list.extend(new_facts.get('witnesses', []))
        case.timeline.extend(new_facts.get('timeline', []))
        case.last_updated = datetime.now()
        
        # Re-analyze case theories with new facts
        case.legal_theories = self._develop_case_theories(
            case.charges, 
            case.facts_summary, 
            {"authorities": case.relevant_authorities}
        )
        
        # Update case strength
        case.case_strength = self._calculate_case_strength(case.legal_theories)
        
        # Save updated case
        self._save_case(case)
        
        logger.info(f"Case {case_number} updated with new facts")
        return True
    
    def get_investigation_recommendations(self, case_number: str) -> Dict[str, Any]:
        """Get investigation recommendations for a case."""
        case = self.load_case(case_number)
        if not case:
            return {"error": "Case not found"}
        
        recommendations = {
            "case_number": case_number,
            "priority_investigations": case.investigation_priorities,
            "factual_gaps": case.factual_gaps,
            "legal_gaps": case.legal_gaps,
            "case_strength": case.case_strength,
            "theories": [
                {
                    "name": theory.name,
                    "strength": theory.strength_score,
                    "investigations": theory.required_investigations
                }
                for theory in case.legal_theories
            ]
        }
        
        return recommendations


def main():
    """Demo of unified case management."""
    # Configure logging
    logging.basicConfig(level=logging.INFO)
    
    # Initialize unified case manager
    manager = UnifiedCaseManager()
    
    # Sample case data
    sample_case = {
        "case_number": "24CF001234",
        "case_name": "State of Florida v. John Doe", 
        "client_name": "DOE, JOHN",
        "case_type": "criminal",
        "charges": ["Possession of Controlled Substance", "Resisting Arrest"],
        "facts_summary": """Defendant was stopped for traffic violation on I-95. Officer claimed to smell marijuana and conducted search of vehicle. Found small baggie with white substance. Defendant became agitated and allegedly resisted when being placed under arrest. Body camera footage available.""",
        "evidence_items": [
            {"type": "physical", "description": "White substance in baggie", "location": "Evidence locker"},
            {"type": "video", "description": "Body camera footage", "location": "Police department"}
        ],
        "witness_list": [
            {"name": "Officer Smith", "role": "Arresting officer"},
            {"name": "Jane Passenger", "role": "Passenger in vehicle"}
        ],
        "jurisdiction": "Florida",
        "court_system": "Circuit Court",
        "court_county": "Broward"
    }
    
    # Create unified case
    print("Creating unified case...")
    case = manager.create_unified_case(sample_case)
    
    print(f"\nCase created successfully!")
    print(f"Case Number: {case.case_number}")
    print(f"Case Strength: {case.case_strength:.2f}")
    print(f"Investigation Priorities: {len(case.investigation_priorities)}")
    print(f"Legal Theories: {len(case.legal_theories)}")
    
    # Get investigation recommendations
    print("\nInvestigation Recommendations:")
    recommendations = manager.get_investigation_recommendations(case.case_number)
    for priority in recommendations["priority_investigations"][:5]:
        print(f"  • {priority}")


if __name__ == "__main__":
    main()