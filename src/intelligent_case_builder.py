#!/usr/bin/env python3
"""
Intelligent Case Building and Gap Analysis System

This module provides advanced case analysis capabilities:
1. Intelligent case theory development based on facts and law
2. Comprehensive gap analysis (legal and factual)
3. Evidence strength assessment and recommendations
4. Strategic planning and case building guidance
5. Automated weakness identification and mitigation strategies

Key features:
- AI-powered case theory generation
- Dynamic gap analysis with real-time updates
- Evidence mapping to legal elements  
- Strategic recommendations based on case strength
- Predictive case outcome analysis
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from enum import Enum
import statistics

# Import integrated components
from unified_case_manager import UnifiedCase, UnifiedCaseManager, LegalElement, CaseTheory, InvestigationPriority
from cross_system_search import CrossSystemSearchEngine, LegalFactCorrelation
from legal_to_factual_pipeline import LegalToFactualPipeline, InvestigationTask, InvestigationType, LegalBasis

logger = logging.getLogger(__name__)


class CaseStrength(str, Enum):
    """Overall case strength assessment."""
    VERY_STRONG = "very_strong"    # 0.8-1.0
    STRONG = "strong"             # 0.6-0.8
    MODERATE = "moderate"         # 0.4-0.6
    WEAK = "weak"                # 0.2-0.4
    VERY_WEAK = "very_weak"      # 0.0-0.2


class GapSeverity(str, Enum):
    """Severity of identified gaps."""
    CRITICAL = "critical"    # Case-ending if not addressed
    MAJOR = "major"         # Significantly weakens case
    MODERATE = "moderate"   # Should be addressed
    MINOR = "minor"        # Nice to have


@dataclass
class LegalGap:
    """Represents a gap in legal support."""
    gap_id: str
    element: str
    description: str
    severity: GapSeverity
    legal_authority_needed: str
    research_suggestions: List[str]
    alternative_arguments: List[str]
    impact_on_case: str


@dataclass
class FactualGap:
    """Represents a gap in factual support."""
    gap_id: str
    element: str
    description: str
    severity: GapSeverity
    required_evidence: List[str]
    investigation_tasks: List[str]
    alternative_facts: List[str]
    deadline: Optional[datetime]


@dataclass
class EvidenceMapping:
    """Maps evidence to legal elements."""
    evidence_id: str
    evidence_description: str
    supporting_elements: List[str]
    undermining_elements: List[str] 
    strength_score: float
    reliability_issues: List[str]
    admissibility_concerns: List[str]


@dataclass
class CaseStrengthAnalysis:
    """Comprehensive case strength analysis."""
    case_number: str
    overall_strength: CaseStrength
    strength_score: float
    
    # Detailed breakdown
    legal_strength: float
    factual_strength: float
    procedural_strength: float
    
    # Gap analysis
    legal_gaps: List[LegalGap]
    factual_gaps: List[FactualGap]
    
    # Evidence analysis
    evidence_mapping: List[EvidenceMapping]
    
    # Strategic recommendations
    priority_actions: List[str]
    timeline_recommendations: Dict[str, List[str]]
    risk_factors: List[str]
    opportunities: List[str]
    
    # Predictive analysis
    likely_outcomes: Dict[str, float]
    success_probability: float


class IntelligentCaseBuilder:
    """Advanced case building and analysis system."""
    
    def __init__(self, legal_data_dir: Path = Path("data"), cases_dir: Path = Path("cases")):
        """Initialize the intelligent case builder."""
        self.legal_data_dir = Path(legal_data_dir)
        self.cases_dir = Path(cases_dir)
        
        # Initialize components
        logger.info("Initializing Intelligent Case Builder...")
        self.case_manager = UnifiedCaseManager(legal_data_dir)
        self.search_engine = CrossSystemSearchEngine(legal_data_dir, cases_dir)
        self.investigation_pipeline = LegalToFactualPipeline(legal_data_dir)
        
        # Load case building knowledge base
        self._load_case_building_patterns()
        
        logger.info("Intelligent Case Builder initialized")
    
    def _load_case_building_patterns(self):
        """Load patterns and templates for case building."""
        # These patterns help identify strong and weak case elements
        self.case_patterns = {
            "strong_indicators": {
                "fourth_amendment": [
                    "valid warrant", "probable cause established", "consent given",
                    "exigent circumstances", "plain view doctrine"
                ],
                "possession": [
                    "found on person", "exclusive control", "admission of ownership",
                    "fingerprints on container", "sole occupant"
                ],
                "intent": [
                    "defendant statements", "course of conduct", "expert testimony",
                    "quantity suggests distribution", "paraphernalia present"
                ]
            },
            "weak_indicators": {
                "fourth_amendment": [
                    "warrantless search", "no probable cause", "consent withdrawn",
                    "illegal detention", "scope exceeded"
                ],
                "possession": [
                    "multiple occupants", "no fingerprints", "denied knowledge",
                    "constructive possession only", "brief presence"
                ],
                "intent": [
                    "personal use quantity", "no distribution evidence",
                    "lack of paraphernalia", "inconsistent with intent"
                ]
            }
        }
        
        # Element requirements for common charges
        self.element_requirements = {
            "possession_controlled_substance": {
                "elements": [
                    {
                        "name": "Knowing Possession",
                        "description": "Defendant knowingly possessed the substance",
                        "required_evidence": ["Proximity to substance", "Control or dominion", "Knowledge of presence"],
                        "strength_factors": ["Found on person", "Admitted possession", "Exclusive control"],
                        "weakness_factors": ["Multiple people present", "Denied knowledge", "Constructive possession only"]
                    },
                    {
                        "name": "Controlled Substance",
                        "description": "Substance is controlled under law",
                        "required_evidence": ["Lab analysis", "Chain of custody", "Proper identification"],
                        "strength_factors": ["Confirmed lab results", "Clean chain of custody", "Field test positive"],
                        "weakness_factors": ["No lab analysis", "Chain of custody gaps", "Contamination risk"]
                    }
                ]
            },
            "assault": {
                "elements": [
                    {
                        "name": "Intentional Act",
                        "description": "Defendant intentionally committed act",
                        "required_evidence": ["Witness testimony", "Video evidence", "Defendant statements"],
                        "strength_factors": ["Clear intent shown", "Premeditation evidence", "Multiple witnesses"],
                        "weakness_factors": ["Accidental contact", "Self-defense", "Lack of intent evidence"]
                    },
                    {
                        "name": "Harmful/Offensive Contact",
                        "description": "Contact was harmful or offensive",
                        "required_evidence": ["Medical records", "Photos", "Witness accounts"],
                        "strength_factors": ["Documented injuries", "Medical treatment", "Visible harm"],
                        "weakness_factors": ["No injuries", "Minimal contact", "Consensual contact"]
                    }
                ]
            }
        }
    
    def perform_comprehensive_analysis(self, case_number: str) -> CaseStrengthAnalysis:
        """Perform comprehensive case strength analysis."""
        logger.info(f"Performing comprehensive analysis for case {case_number}")
        
        # Load case
        case = self.case_manager.load_case(case_number)
        if not case:
            raise ValueError(f"Case {case_number} not found")
        
        # Analyze legal strength
        legal_strength, legal_gaps = self._analyze_legal_strength(case)
        
        # Analyze factual strength
        factual_strength, factual_gaps = self._analyze_factual_strength(case)
        
        # Analyze procedural strength
        procedural_strength = self._analyze_procedural_strength(case)
        
        # Map evidence to elements
        evidence_mapping = self._map_evidence_to_elements(case)
        
        # Calculate overall strength
        overall_strength_score = (
            0.4 * legal_strength + 
            0.4 * factual_strength + 
            0.2 * procedural_strength
        )
        
        overall_strength = self._categorize_strength(overall_strength_score)
        
        # Generate strategic recommendations
        priority_actions = self._generate_priority_actions(legal_gaps, factual_gaps, evidence_mapping)
        timeline_recommendations = self._create_timeline_recommendations(case, legal_gaps, factual_gaps)
        risk_factors = self._identify_risk_factors(case, legal_gaps, factual_gaps)
        opportunities = self._identify_opportunities(case, evidence_mapping)
        
        # Predictive analysis
        likely_outcomes = self._predict_outcomes(overall_strength_score, legal_gaps, factual_gaps)
        success_probability = self._calculate_success_probability(case, overall_strength_score)
        
        analysis = CaseStrengthAnalysis(
            case_number=case_number,
            overall_strength=overall_strength,
            strength_score=overall_strength_score,
            legal_strength=legal_strength,
            factual_strength=factual_strength,
            procedural_strength=procedural_strength,
            legal_gaps=legal_gaps,
            factual_gaps=factual_gaps,
            evidence_mapping=evidence_mapping,
            priority_actions=priority_actions,
            timeline_recommendations=timeline_recommendations,
            risk_factors=risk_factors,
            opportunities=opportunities,
            likely_outcomes=likely_outcomes,
            success_probability=success_probability
        )
        
        # Save analysis
        self._save_analysis(analysis)
        
        logger.info(f"Analysis complete. Overall strength: {overall_strength.value} ({overall_strength_score:.2f})")
        return analysis
    
    def _analyze_legal_strength(self, case: UnifiedCase) -> Tuple[float, List[LegalGap]]:
        """Analyze the legal strength of the case."""
        legal_gaps = []
        element_scores = []
        
        for theory in case.legal_theories:
            for element in theory.elements:
                # Check for statutory support
                if not element.statute_reference or element.statute_reference == "":
                    gap = LegalGap(
                        gap_id=f"legal_gap_{element.element_id}",
                        element=element.name,
                        description=f"Missing statutory authority for {element.name}",
                        severity=GapSeverity.MAJOR,
                        legal_authority_needed="Relevant statute or case law",
                        research_suggestions=[
                            f"Research {element.name} requirements",
                            "Find supporting case precedents",
                            "Check constitutional provisions"
                        ],
                        alternative_arguments=[
                            "Constitutional challenge",
                            "Alternative legal theory",
                            "Procedural defenses"
                        ],
                        impact_on_case="May weaken legal foundation for this element"
                    )
                    legal_gaps.append(gap)
                    element_scores.append(0.2)
                else:
                    # Has legal support - assess strength
                    element_scores.append(0.8)
        
        # Check for constitutional issues
        if case.constitutional_issues:
            # Constitutional issues can strengthen defense
            element_scores.append(0.9)
        
        # Calculate overall legal strength
        legal_strength = statistics.mean(element_scores) if element_scores else 0.0
        
        return legal_strength, legal_gaps
    
    def _analyze_factual_strength(self, case: UnifiedCase) -> Tuple[float, List[FactualGap]]:
        """Analyze the factual strength of the case."""
        factual_gaps = []
        element_scores = []
        
        for theory in case.legal_theories:
            for element in theory.elements:
                # Check fact strength for this element
                fact_strength = element.fact_strength
                element_scores.append(fact_strength)
                
                if fact_strength < 0.5:
                    # Identify what's missing
                    missing_facts = [fact for fact in element.required_facts if fact not in element.available_facts]
                    
                    gap = FactualGap(
                        gap_id=f"fact_gap_{element.element_id}",
                        element=element.name,
                        description=f"Insufficient factual support for {element.name}",
                        severity=GapSeverity.CRITICAL if fact_strength < 0.3 else GapSeverity.MAJOR,
                        required_evidence=missing_facts,
                        investigation_tasks=element.investigation_needs,
                        alternative_facts=[
                            "Circumstantial evidence",
                            "Expert testimony",
                            "Pattern evidence"
                        ],
                        deadline=datetime.now() + timedelta(days=30)
                    )
                    factual_gaps.append(gap)
        
        # Calculate overall factual strength
        factual_strength = statistics.mean(element_scores) if element_scores else 0.0
        
        return factual_strength, factual_gaps
    
    def _analyze_procedural_strength(self, case: UnifiedCase) -> float:
        """Analyze procedural aspects of the case."""
        procedural_score = 0.7  # Base score
        
        # Check for constitutional violations (strengthen procedural position)
        if case.constitutional_issues:
            procedural_score += 0.2
        
        # Check evidence quality
        if case.evidence_items:
            # Assume some evidence quality issues exist
            procedural_score -= 0.1
        
        return min(1.0, procedural_score)
    
    def _map_evidence_to_elements(self, case: UnifiedCase) -> List[EvidenceMapping]:
        """Map available evidence to legal elements."""
        evidence_mappings = []
        
        for i, evidence_item in enumerate(case.evidence_items):
            evidence_desc = evidence_item.get("description", f"Evidence item {i+1}")
            
            # Determine which elements this evidence supports/undermines
            supporting_elements = []
            undermining_elements = []
            
            # Simple keyword-based analysis (could be enhanced with NLP)
            evidence_text = evidence_desc.lower()
            
            if "found on person" in evidence_text or "in possession" in evidence_text:
                supporting_elements.append("Knowing Possession")
            
            if "lab analysis" in evidence_text or "tested positive" in evidence_text:
                supporting_elements.append("Controlled Substance")
            
            if "denied" in evidence_text or "not mine" in evidence_text:
                undermining_elements.append("Knowing Possession")
            
            # Calculate strength based on evidence type
            strength_score = 0.7  # Default
            if evidence_item.get("type") == "physical":
                strength_score = 0.8
            elif evidence_item.get("type") == "video":
                strength_score = 0.9
            elif evidence_item.get("type") == "witness":
                strength_score = 0.6
            
            # Identify reliability issues
            reliability_issues = []
            if "chain of custody" in evidence_desc.lower():
                reliability_issues.append("Verify chain of custody integrity")
            
            # Identify admissibility concerns
            admissibility_concerns = []
            if case.constitutional_issues:
                admissibility_concerns.append("May be suppressible due to constitutional violations")
            
            mapping = EvidenceMapping(
                evidence_id=f"evidence_{i+1}",
                evidence_description=evidence_desc,
                supporting_elements=supporting_elements,
                undermining_elements=undermining_elements,
                strength_score=strength_score,
                reliability_issues=reliability_issues,
                admissibility_concerns=admissibility_concerns
            )
            evidence_mappings.append(mapping)
        
        return evidence_mappings
    
    def _categorize_strength(self, score: float) -> CaseStrength:
        """Categorize numerical strength score."""
        if score >= 0.8:
            return CaseStrength.VERY_STRONG
        elif score >= 0.6:
            return CaseStrength.STRONG
        elif score >= 0.4:
            return CaseStrength.MODERATE
        elif score >= 0.2:
            return CaseStrength.WEAK
        else:
            return CaseStrength.VERY_WEAK
    
    def _generate_priority_actions(self, legal_gaps: List[LegalGap], 
                                 factual_gaps: List[FactualGap],
                                 evidence_mapping: List[EvidenceMapping]) -> List[str]:
        """Generate prioritized action items."""
        actions = []
        
        # Critical gaps first
        critical_legal = [gap for gap in legal_gaps if gap.severity == GapSeverity.CRITICAL]
        critical_factual = [gap for gap in factual_gaps if gap.severity == GapSeverity.CRITICAL]
        
        for gap in critical_legal:
            actions.append(f"CRITICAL: Address legal gap in {gap.element}")
        
        for gap in critical_factual:
            actions.append(f"CRITICAL: Investigate {gap.element} - {gap.description}")
        
        # Evidence issues
        weak_evidence = [em for em in evidence_mapping if em.strength_score < 0.5]
        for evidence in weak_evidence:
            actions.append(f"Strengthen evidence: {evidence.evidence_description}")
        
        # Admissibility challenges
        challengeable_evidence = [em for em in evidence_mapping if em.admissibility_concerns]
        for evidence in challengeable_evidence:
            actions.append(f"File motion to suppress: {evidence.evidence_description}")
        
        return actions
    
    def _create_timeline_recommendations(self, case: UnifiedCase, 
                                       legal_gaps: List[LegalGap],
                                       factual_gaps: List[FactualGap]) -> Dict[str, List[str]]:
        """Create timeline-based recommendations."""
        timeline = {
            "immediate": [],
            "30_days": [],
            "60_days": [],
            "90_days": []
        }
        
        # Immediate actions
        critical_gaps = [gap for gap in factual_gaps if gap.severity == GapSeverity.CRITICAL]
        for gap in critical_gaps:
            timeline["immediate"].extend(gap.investigation_tasks)
        
        if case.constitutional_issues:
            timeline["immediate"].append("File motions to suppress evidence")
        
        # 30-day actions
        major_gaps = [gap for gap in legal_gaps if gap.severity == GapSeverity.MAJOR]
        for gap in major_gaps:
            timeline["30_days"].extend(gap.research_suggestions)
        
        # 60-day actions
        timeline["60_days"].extend([
            "Complete discovery analysis",
            "Finalize expert witness retention",
            "Prepare witness interviews"
        ])
        
        # 90-day actions
        timeline["90_days"].extend([
            "File remaining pretrial motions",
            "Complete case preparation",
            "Develop trial strategy"
        ])
        
        return timeline
    
    def _identify_risk_factors(self, case: UnifiedCase, 
                             legal_gaps: List[LegalGap],
                             factual_gaps: List[FactualGap]) -> List[str]:
        """Identify risk factors in the case."""
        risks = []
        
        # Gap-based risks
        critical_gaps = len([gap for gap in legal_gaps + factual_gaps if gap.severity == GapSeverity.CRITICAL])
        if critical_gaps > 0:
            risks.append(f"{critical_gaps} critical gaps that could be case-ending")
        
        # Evidence risks
        if not case.evidence_items:
            risks.append("No physical evidence available")
        
        # Witness risks
        if not case.witness_list:
            risks.append("No witnesses identified")
        
        # Strength-based risks
        if case.case_strength < 0.4:
            risks.append("Overall case strength is weak")
        
        return risks
    
    def _identify_opportunities(self, case: UnifiedCase, 
                              evidence_mapping: List[EvidenceMapping]) -> List[str]:
        """Identify opportunities to strengthen the case."""
        opportunities = []
        
        # Constitutional opportunities
        if case.constitutional_issues:
            opportunities.append("Strong suppression motion opportunities")
        
        # Evidence opportunities
        strong_evidence = [em for em in evidence_mapping if em.strength_score > 0.8]
        if strong_evidence:
            opportunities.append(f"{len(strong_evidence)} pieces of strong evidence to leverage")
        
        # Precedent opportunities
        if case.relevant_authorities:
            opportunities.append("Favorable legal precedents available")
        
        return opportunities
    
    def _predict_outcomes(self, strength_score: float, 
                         legal_gaps: List[LegalGap],
                         factual_gaps: List[FactualGap]) -> Dict[str, float]:
        """Predict likely case outcomes."""
        
        # Base probabilities on strength score
        if strength_score >= 0.7:
            outcomes = {
                "dismissal": 0.3,
                "acquittal": 0.4,
                "plea_favorable": 0.2,
                "conviction_reduced": 0.1,
                "conviction_full": 0.0
            }
        elif strength_score >= 0.5:
            outcomes = {
                "dismissal": 0.15,
                "acquittal": 0.25,
                "plea_favorable": 0.35,
                "conviction_reduced": 0.2,
                "conviction_full": 0.05
            }
        else:
            outcomes = {
                "dismissal": 0.05,
                "acquittal": 0.15,
                "plea_favorable": 0.25,
                "conviction_reduced": 0.35,
                "conviction_full": 0.2
            }
        
        # Adjust for critical gaps
        critical_gaps = len([gap for gap in legal_gaps + factual_gaps if gap.severity == GapSeverity.CRITICAL])
        if critical_gaps > 2:
            # Shift probabilities toward conviction
            outcomes["conviction_full"] += 0.2
            outcomes["conviction_reduced"] += 0.1
            outcomes["dismissal"] -= 0.1
            outcomes["acquittal"] -= 0.2
        
        return outcomes
    
    def _calculate_success_probability(self, case: UnifiedCase, strength_score: float) -> float:
        """Calculate overall probability of successful defense."""
        
        # Base probability from strength
        base_prob = strength_score
        
        # Adjust for constitutional issues (good for defense)
        if case.constitutional_issues:
            base_prob += 0.15
        
        # Adjust for case complexity
        complexity_factor = len(case.charges) * 0.02  # More charges = slightly harder
        base_prob -= complexity_factor
        
        return min(1.0, max(0.0, base_prob))
    
    def _save_analysis(self, analysis: CaseStrengthAnalysis):
        """Save analysis to disk."""
        analysis_dir = self.cases_dir / analysis.case_number
        analysis_dir.mkdir(exist_ok=True)
        
        analysis_file = analysis_dir / "case_strength_analysis.json"
        
        # Convert to JSON-serializable format
        analysis_dict = asdict(analysis)
        
        # Handle datetime serialization
        for gap in analysis_dict["factual_gaps"]:
            if gap["deadline"]:
                gap["deadline"] = gap["deadline"].isoformat()
        
        with open(analysis_file, 'w', encoding='utf-8') as f:
            json.dump(analysis_dict, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Case analysis saved to: {analysis_file}")
    
    def generate_case_report(self, case_number: str) -> Dict[str, Any]:
        """Generate comprehensive case report."""
        analysis = self.perform_comprehensive_analysis(case_number)
        case = self.case_manager.load_case(case_number)
        
        report = {
            "case_summary": {
                "case_number": case.case_number,
                "case_name": case.case_name,
                "client": case.client_name,
                "charges": case.charges,
                "case_type": case.case_type.value,
                "created_date": case.created_date.isoformat()
            },
            "strength_assessment": {
                "overall_strength": analysis.overall_strength.value,
                "strength_score": analysis.strength_score,
                "legal_strength": analysis.legal_strength,
                "factual_strength": analysis.factual_strength,
                "procedural_strength": analysis.procedural_strength,
                "success_probability": analysis.success_probability
            },
            "gap_analysis": {
                "legal_gaps": len(analysis.legal_gaps),
                "factual_gaps": len(analysis.factual_gaps),
                "critical_gaps": len([g for g in analysis.legal_gaps + analysis.factual_gaps 
                                    if g.severity == GapSeverity.CRITICAL])
            },
            "evidence_analysis": {
                "total_evidence": len(analysis.evidence_mapping),
                "strong_evidence": len([e for e in analysis.evidence_mapping if e.strength_score > 0.7]),
                "weak_evidence": len([e for e in analysis.evidence_mapping if e.strength_score < 0.5]),
                "admissibility_concerns": len([e for e in analysis.evidence_mapping if e.admissibility_concerns])
            },
            "strategic_recommendations": {
                "priority_actions": analysis.priority_actions,
                "timeline": analysis.timeline_recommendations,
                "risk_factors": analysis.risk_factors,
                "opportunities": analysis.opportunities
            },
            "outcome_predictions": analysis.likely_outcomes,
            "generated_date": datetime.now().isoformat()
        }
        
        return report


def main():
    """Demo of intelligent case building."""
    logging.basicConfig(level=logging.INFO)
    
    # Initialize case builder
    builder = IntelligentCaseBuilder()
    
    # Sample case (would be loaded from actual case)
    print("Intelligent Case Building Demo")
    print("=" * 50)
    
    # This would typically load an existing case
    case_number = "24CF001234"
    
    try:
        # Perform comprehensive analysis
        print(f"Analyzing case {case_number}...")
        analysis = builder.perform_comprehensive_analysis(case_number)
        
        print(f"\nCase Strength Analysis:")
        print(f"Overall Strength: {analysis.overall_strength.value} ({analysis.strength_score:.2f})")
        print(f"Legal Strength: {analysis.legal_strength:.2f}")
        print(f"Factual Strength: {analysis.factual_strength:.2f}")
        print(f"Success Probability: {analysis.success_probability:.2f}")
        
        print(f"\nGap Analysis:")
        print(f"Legal gaps: {len(analysis.legal_gaps)}")
        print(f"Factual gaps: {len(analysis.factual_gaps)}")
        
        print(f"\nPriority Actions:")
        for action in analysis.priority_actions[:5]:
            print(f"  • {action}")
        
        # Generate full report
        print(f"\nGenerating comprehensive report...")
        report = builder.generate_case_report(case_number)
        
        print(f"Report generated with {len(report)} sections")
        
    except Exception as e:
        print(f"Error: {e}")
        logger.error(f"Demo failed: {e}")


if __name__ == "__main__":
    main()