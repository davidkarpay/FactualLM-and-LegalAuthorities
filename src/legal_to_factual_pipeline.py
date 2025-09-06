#!/usr/bin/env python3
"""
Legal Research to Factual Investigation Pipeline

This module creates the bridge between legal analysis and factual investigation:
1. Takes legal requirements (elements, statutes, precedents) from Legal Authorities
2. Converts them into specific factual investigation tasks for FactualLM
3. Prioritizes investigations based on legal importance
4. Generates investigation templates and checklists
5. Creates feedback loops between discovered facts and legal analysis

Key workflow:
Legal Analysis → Investigation Planning → Fact Gathering → Legal Re-analysis
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from enum import Enum

# Import legal authorities components
from unified_legal_search import ComprehensiveLegalSearchEngine  
from legal_rag_interface import LegalRAGInterface

logger = logging.getLogger(__name__)


class InvestigationType(str, Enum):
    """Types of factual investigations."""
    WITNESS_INTERVIEW = "witness_interview"
    DOCUMENT_REVIEW = "document_review"
    EXPERT_ANALYSIS = "expert_analysis"
    SCENE_INVESTIGATION = "scene_investigation"
    RECORD_SUBPOENA = "record_subpoena"
    SURVEILLANCE_REVIEW = "surveillance_review"
    FORENSIC_ANALYSIS = "forensic_analysis"
    BACKGROUND_CHECK = "background_check"


class LegalBasis(str, Enum):
    """Legal basis for investigations."""
    ESSENTIAL_ELEMENT = "essential_element"  # Must prove/disprove to win
    CONSTITUTIONAL_ISSUE = "constitutional_issue"  # Constitutional violation
    CREDIBILITY_IMPEACHMENT = "credibility_impeachment"  # Impeach witness
    MITIGATION = "mitigation"  # Sentencing mitigation
    AFFIRMATIVE_DEFENSE = "affirmative_defense"  # Self-defense, etc.


@dataclass
class InvestigationTask:
    """Represents a specific investigation task."""
    task_id: str
    task_type: InvestigationType
    description: str
    legal_basis: LegalBasis
    legal_element: str  # Which legal element this supports
    priority: int  # 1-5, 5 being highest
    deadline: Optional[datetime]
    
    # Task details
    specific_questions: List[str]
    required_documents: List[str]
    potential_witnesses: List[str]
    expected_outcome: str
    
    # Legal context
    statute_reference: str
    case_precedents: List[str]
    constitutional_provisions: List[str]
    
    # Status tracking
    status: str = "pending"  # pending, in_progress, completed
    findings: Optional[str] = None
    impact_on_case: Optional[str] = None


@dataclass
class InvestigationPlan:
    """Complete investigation plan for a case."""
    case_number: str
    created_date: datetime
    legal_theory: str
    
    # Organized by priority
    critical_tasks: List[InvestigationTask]
    high_priority_tasks: List[InvestigationTask]
    medium_priority_tasks: List[InvestigationTask]
    low_priority_tasks: List[InvestigationTask]
    
    # Timeline
    investigation_deadline: datetime
    milestones: List[Dict[str, Any]]
    
    # Resources needed
    estimated_hours: int
    required_experts: List[str]
    budget_estimate: float


class LegalToFactualPipeline:
    """Pipeline for converting legal analysis into factual investigation plans."""
    
    def __init__(self, legal_data_dir: Path = Path("data")):
        """Initialize the pipeline."""
        self.legal_data_dir = Path(legal_data_dir)
        
        # Initialize legal components
        self.legal_search = ComprehensiveLegalSearchEngine()
        self.legal_rag = LegalRAGInterface(legal_data_dir)
        
        # Load knowledge base for legal-to-factual mapping
        self._load_investigation_templates()
        
        logger.info("Legal to Factual Pipeline initialized")
    
    def _load_investigation_templates(self):
        """Load templates that map legal issues to investigation tasks."""
        # These templates define common investigation patterns for legal issues
        self.investigation_templates = {
            "fourth_amendment": {
                "legal_basis": LegalBasis.CONSTITUTIONAL_ISSUE,
                "investigations": [
                    {
                        "type": InvestigationType.DOCUMENT_REVIEW,
                        "description": "Review search warrant and supporting affidavit",
                        "questions": [
                            "Was warrant supported by probable cause?",
                            "Were all requirements of warrant followed?",
                            "Was scope of search exceeded?"
                        ]
                    },
                    {
                        "type": InvestigationType.WITNESS_INTERVIEW,
                        "description": "Interview witnesses to search",
                        "questions": [
                            "What did witness observe during search?",
                            "Did officers exceed scope of warrant?",
                            "Any Miranda violations observed?"
                        ]
                    }
                ]
            },
            "possession_charge": {
                "legal_basis": LegalBasis.ESSENTIAL_ELEMENT,
                "investigations": [
                    {
                        "type": InvestigationType.FORENSIC_ANALYSIS,
                        "description": "Chain of custody analysis",
                        "questions": [
                            "Was chain of custody maintained?",
                            "Any gaps in evidence handling?",
                            "Lab analysis properly conducted?"
                        ]
                    },
                    {
                        "type": InvestigationType.SCENE_INVESTIGATION,
                        "description": "Investigate possession circumstances",
                        "questions": [
                            "Where exactly was substance found?",
                            "Could others have possessed it?",
                            "Evidence of knowledge/control?"
                        ]
                    }
                ]
            },
            "witness_credibility": {
                "legal_basis": LegalBasis.CREDIBILITY_IMPEACHMENT,
                "investigations": [
                    {
                        "type": InvestigationType.BACKGROUND_CHECK,
                        "description": "Research witness background",
                        "questions": [
                            "Prior convictions affecting credibility?",
                            "Bias or motive to lie?",
                            "Inconsistent statements?"
                        ]
                    },
                    {
                        "type": InvestigationType.DOCUMENT_REVIEW,
                        "description": "Compare witness statements",
                        "questions": [
                            "Contradictions between statements?",
                            "Changes over time?",
                            "Inconsistent with physical evidence?"
                        ]
                    }
                ]
            }
        }
    
    def create_investigation_plan(self, legal_analysis: Dict[str, Any], case_data: Dict[str, Any]) -> InvestigationPlan:
        """Create comprehensive investigation plan based on legal analysis."""
        logger.info(f"Creating investigation plan for case {case_data.get('case_number')}")
        
        case_number = case_data["case_number"]
        charges = case_data.get("charges", [])
        facts = case_data.get("facts_summary", "")
        
        # Generate investigation tasks for each charge
        all_tasks = []
        
        for charge in charges:
            charge_tasks = self._generate_tasks_for_charge(charge, legal_analysis, case_data)
            all_tasks.extend(charge_tasks)
        
        # Add constitutional issue investigations
        if legal_analysis.get("constitutional_issues"):
            constitutional_tasks = self._generate_constitutional_tasks(
                legal_analysis["constitutional_issues"], 
                case_data
            )
            all_tasks.extend(constitutional_tasks)
        
        # Categorize by priority
        critical_tasks = [task for task in all_tasks if task.priority >= 5]
        high_priority_tasks = [task for task in all_tasks if task.priority == 4]
        medium_priority_tasks = [task for task in all_tasks if task.priority == 3]
        low_priority_tasks = [task for task in all_tasks if task.priority <= 2]
        
        # Create timeline and milestones
        milestones = self._create_investigation_milestones(all_tasks)
        investigation_deadline = datetime.now() + timedelta(days=90)  # Default 90 days
        
        # Estimate resources
        estimated_hours = sum(self._estimate_task_hours(task) for task in all_tasks)
        required_experts = list(set(task.potential_witnesses for task in all_tasks if task.task_type == InvestigationType.EXPERT_ANALYSIS))
        
        plan = InvestigationPlan(
            case_number=case_number,
            created_date=datetime.now(),
            legal_theory=self._extract_primary_theory(legal_analysis),
            critical_tasks=critical_tasks,
            high_priority_tasks=high_priority_tasks,
            medium_priority_tasks=medium_priority_tasks,
            low_priority_tasks=low_priority_tasks,
            investigation_deadline=investigation_deadline,
            milestones=milestones,
            estimated_hours=estimated_hours,
            required_experts=required_experts[0] if required_experts else [],
            budget_estimate=estimated_hours * 150.0  # $150/hour estimate
        )
        
        logger.info(f"Investigation plan created with {len(all_tasks)} tasks")
        return plan
    
    def _generate_tasks_for_charge(self, charge: str, legal_analysis: Dict[str, Any], case_data: Dict[str, Any]) -> List[InvestigationTask]:
        """Generate specific investigation tasks for a charge."""
        tasks = []
        
        # Use legal analysis to identify required elements
        elements = legal_analysis.get("elements", {}).get(charge, {})
        
        # Map charge to investigation templates
        charge_lower = charge.lower()
        
        if "possession" in charge_lower:
            template_tasks = self.investigation_templates.get("possession_charge", {}).get("investigations", [])
            for template in template_tasks:
                task = self._create_task_from_template(template, charge, case_data, 5)
                tasks.append(task)
        
        if "assault" in charge_lower:
            # Witness interviews for assault
            witness_task = InvestigationTask(
                task_id=f"witness_assault_{charge.replace(' ', '_')}",
                task_type=InvestigationType.WITNESS_INTERVIEW,
                description="Interview witnesses to alleged assault",
                legal_basis=LegalBasis.ESSENTIAL_ELEMENT,
                legal_element="Intent and Physical Contact",
                priority=5,
                deadline=datetime.now() + timedelta(days=30),
                specific_questions=[
                    "Did defendant make intentional physical contact?",
                    "Was contact harmful or offensive?",
                    "What was defendant's intent?",
                    "Any provocation or self-defense?"
                ],
                required_documents=["Witness statements", "Medical records"],
                potential_witnesses=case_data.get("witness_list", []),
                expected_outcome="Determine if elements of assault can be proven",
                statute_reference="Fla. Stat. § 784.011",
                case_precedents=[],
                constitutional_provisions=[]
            )
            tasks.append(witness_task)
        
        # Add DUI-specific tasks
        if "dui" in charge_lower or "driving under" in charge_lower:
            # Field sobriety test analysis
            fst_task = InvestigationTask(
                task_id=f"fst_analysis_{charge.replace(' ', '_')}",
                task_type=InvestigationType.EXPERT_ANALYSIS,
                description="Expert analysis of field sobriety tests",
                legal_basis=LegalBasis.ESSENTIAL_ELEMENT,
                legal_element="Impairment Evidence",
                priority=4,
                deadline=datetime.now() + timedelta(days=45),
                specific_questions=[
                    "Were FSTs administered properly?",
                    "Environmental factors affecting performance?",
                    "Medical conditions affecting results?",
                    "Officer training and certification?"
                ],
                required_documents=["Body camera footage", "FST manual", "Officer training records"],
                potential_witnesses=["DUI expert"],
                expected_outcome="Challenge reliability of FST evidence",
                statute_reference="Fla. Stat. § 316.193",
                case_precedents=[],
                constitutional_provisions=[]
            )
            tasks.append(fst_task)
        
        return tasks
    
    def _generate_constitutional_tasks(self, constitutional_issues: List[str], case_data: Dict[str, Any]) -> List[InvestigationTask]:
        """Generate tasks for constitutional issues."""
        tasks = []
        
        for issue in constitutional_issues:
            if "search" in issue or "seizure" in issue:
                template_tasks = self.investigation_templates.get("fourth_amendment", {}).get("investigations", [])
                for template in template_tasks:
                    task = self._create_task_from_template(template, issue, case_data, 5)
                    task.legal_basis = LegalBasis.CONSTITUTIONAL_ISSUE
                    task.constitutional_provisions = ["Fourth Amendment", "Article I, Section 12 (Fla. Const.)"]
                    tasks.append(task)
            
            if "miranda" in issue:
                miranda_task = InvestigationTask(
                    task_id=f"miranda_analysis_{issue.replace(' ', '_')}",
                    task_type=InvestigationType.DOCUMENT_REVIEW,
                    description="Analyze Miranda rights compliance",
                    legal_basis=LegalBasis.CONSTITUTIONAL_ISSUE,
                    legal_element="Miranda Compliance",
                    priority=5,
                    deadline=datetime.now() + timedelta(days=21),
                    specific_questions=[
                        "Were Miranda rights properly administered?",
                        "Did defendant knowingly waive rights?",
                        "Was interrogation custodial?",
                        "Any coercive circumstances?"
                    ],
                    required_documents=["Audio/video of interrogation", "Written waiver"],
                    potential_witnesses=["Interrogating officers"],
                    expected_outcome="Suppress statements if Miranda violated",
                    statute_reference="",
                    case_precedents=["Miranda v. Arizona, 384 U.S. 436 (1966)"],
                    constitutional_provisions=["Fifth Amendment", "Article I, Section 9 (Fla. Const.)"]
                )
                tasks.append(miranda_task)
        
        return tasks
    
    def _create_task_from_template(self, template: Dict[str, Any], legal_issue: str, case_data: Dict[str, Any], priority: int) -> InvestigationTask:
        """Create investigation task from template."""
        task_id = f"{template['type'].value}_{legal_issue.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}"
        
        return InvestigationTask(
            task_id=task_id,
            task_type=InvestigationType(template["type"]),
            description=template["description"],
            legal_basis=LegalBasis.ESSENTIAL_ELEMENT,
            legal_element=legal_issue,
            priority=priority,
            deadline=datetime.now() + timedelta(days=30),
            specific_questions=template.get("questions", []),
            required_documents=template.get("documents", []),
            potential_witnesses=case_data.get("witness_list", []),
            expected_outcome=f"Support defense of {legal_issue}",
            statute_reference="",
            case_precedents=[],
            constitutional_provisions=[]
        )
    
    def _create_investigation_milestones(self, tasks: List[InvestigationTask]) -> List[Dict[str, Any]]:
        """Create investigation timeline milestones."""
        milestones = []
        
        # Group tasks by deadline
        task_groups = {}
        for task in tasks:
            if task.deadline:
                week = task.deadline.strftime("%Y-W%U")
                if week not in task_groups:
                    task_groups[week] = []
                task_groups[week].append(task)
        
        # Create milestones
        for week, week_tasks in task_groups.items():
            critical_count = len([t for t in week_tasks if t.priority >= 5])
            milestone = {
                "date": week,
                "description": f"Complete {len(week_tasks)} investigations ({critical_count} critical)",
                "tasks": [t.task_id for t in week_tasks]
            }
            milestones.append(milestone)
        
        return sorted(milestones, key=lambda x: x["date"])
    
    def _estimate_task_hours(self, task: InvestigationTask) -> int:
        """Estimate hours required for a task."""
        base_hours = {
            InvestigationType.WITNESS_INTERVIEW: 4,
            InvestigationType.DOCUMENT_REVIEW: 6,
            InvestigationType.EXPERT_ANALYSIS: 12,
            InvestigationType.SCENE_INVESTIGATION: 8,
            InvestigationType.RECORD_SUBPOENA: 3,
            InvestigationType.SURVEILLANCE_REVIEW: 10,
            InvestigationType.FORENSIC_ANALYSIS: 15,
            InvestigationType.BACKGROUND_CHECK: 2
        }
        
        return base_hours.get(task.task_type, 5)
    
    def _extract_primary_theory(self, legal_analysis: Dict[str, Any]) -> str:
        """Extract the primary legal theory from analysis."""
        if legal_analysis.get("constitutional_issues"):
            return "Constitutional Violations"
        elif legal_analysis.get("elements"):
            return "Challenge Elements of Offense"
        else:
            return "General Defense Strategy"
    
    def update_investigation_with_findings(self, plan: InvestigationPlan, task_id: str, findings: str) -> Tuple[InvestigationPlan, Dict[str, Any]]:
        """Update investigation plan with new findings and analyze legal impact."""
        
        # Find the task
        all_tasks = (plan.critical_tasks + plan.high_priority_tasks + 
                    plan.medium_priority_tasks + plan.low_priority_tasks)
        
        task = None
        for t in all_tasks:
            if t.task_id == task_id:
                task = t
                break
        
        if not task:
            return plan, {"error": "Task not found"}
        
        # Update task with findings
        task.findings = findings
        task.status = "completed"
        
        # Analyze legal impact of findings
        legal_impact = self._analyze_legal_impact(task, findings)
        task.impact_on_case = legal_impact["summary"]
        
        # Generate follow-up investigations if needed
        follow_up_tasks = self._generate_follow_up_tasks(task, findings)
        
        # Add follow-up tasks to appropriate priority levels
        for follow_up in follow_up_tasks:
            if follow_up.priority >= 5:
                plan.critical_tasks.append(follow_up)
            elif follow_up.priority == 4:
                plan.high_priority_tasks.append(follow_up)
            elif follow_up.priority == 3:
                plan.medium_priority_tasks.append(follow_up)
            else:
                plan.low_priority_tasks.append(follow_up)
        
        return plan, legal_impact
    
    def _analyze_legal_impact(self, task: InvestigationTask, findings: str) -> Dict[str, Any]:
        """Analyze the legal impact of investigation findings."""
        impact = {
            "task_id": task.task_id,
            "summary": "",
            "strength_change": 0.0,  # -1.0 to 1.0
            "new_legal_issues": [],
            "recommended_actions": []
        }
        
        # Analyze based on task type and findings
        findings_lower = findings.lower()
        
        if task.legal_basis == LegalBasis.CONSTITUTIONAL_ISSUE:
            if "violation" in findings_lower:
                impact["summary"] = "Constitutional violation confirmed - strong suppression motion"
                impact["strength_change"] = 0.8
                impact["recommended_actions"] = ["File motion to suppress", "Research exclusionary rule"]
            else:
                impact["summary"] = "No constitutional violation found"
                impact["strength_change"] = -0.3
        
        elif task.legal_basis == LegalBasis.ESSENTIAL_ELEMENT:
            if "missing" in findings_lower or "gap" in findings_lower:
                impact["summary"] = "Gap found in prosecution's proof of essential element"
                impact["strength_change"] = 0.5
                impact["recommended_actions"] = ["Motion for directed verdict", "Challenge sufficiency"]
            elif "strong evidence" in findings_lower:
                impact["summary"] = "Prosecution has strong evidence for this element"
                impact["strength_change"] = -0.4
        
        elif task.legal_basis == LegalBasis.CREDIBILITY_IMPEACHMENT:
            if "inconsistent" in findings_lower or "bias" in findings_lower:
                impact["summary"] = "Impeachment evidence found against witness"
                impact["strength_change"] = 0.3
                impact["recommended_actions"] = ["Prepare cross-examination", "Investigate further"]
        
        return impact
    
    def _generate_follow_up_tasks(self, completed_task: InvestigationTask, findings: str) -> List[InvestigationTask]:
        """Generate follow-up investigation tasks based on findings."""
        follow_up_tasks = []
        findings_lower = findings.lower()
        
        # Constitutional violation found - need expert
        if completed_task.legal_basis == LegalBasis.CONSTITUTIONAL_ISSUE and "violation" in findings_lower:
            expert_task = InvestigationTask(
                task_id=f"expert_constitutional_{datetime.now().strftime('%Y%m%d_%H%M')}",
                task_type=InvestigationType.EXPERT_ANALYSIS,
                description="Constitutional law expert analysis",
                legal_basis=LegalBasis.CONSTITUTIONAL_ISSUE,
                legal_element=completed_task.legal_element,
                priority=5,
                deadline=datetime.now() + timedelta(days=21),
                specific_questions=[
                    "Strength of constitutional violation claim?",
                    "Precedent cases supporting motion?",
                    "Likelihood of suppression?"
                ],
                required_documents=["Investigation findings", "Relevant case law"],
                potential_witnesses=["Constitutional law expert"],
                expected_outcome="Expert opinion for suppression motion",
                statute_reference="",
                case_precedents=[],
                constitutional_provisions=completed_task.constitutional_provisions
            )
            follow_up_tasks.append(expert_task)
        
        # Witness credibility issues - need more background
        if "inconsistent" in findings_lower and completed_task.task_type == InvestigationType.WITNESS_INTERVIEW:
            background_task = InvestigationTask(
                task_id=f"deep_background_{datetime.now().strftime('%Y%m%d_%H%M')}",
                task_type=InvestigationType.BACKGROUND_CHECK,
                description="Deep background investigation of witness",
                legal_basis=LegalBasis.CREDIBILITY_IMPEACHMENT,
                legal_element="Witness Credibility",
                priority=4,
                deadline=datetime.now() + timedelta(days=14),
                specific_questions=[
                    "Criminal history details?",
                    "Financial motivations?",
                    "Relationship to parties?"
                ],
                required_documents=["Court records", "Financial records"],
                potential_witnesses=[],
                expected_outcome="Comprehensive impeachment material",
                statute_reference="",
                case_precedents=[],
                constitutional_provisions=[]
            )
            follow_up_tasks.append(background_task)
        
        return follow_up_tasks
    
    def export_investigation_checklist(self, plan: InvestigationPlan, output_path: Path):
        """Export investigation plan as a practical checklist."""
        checklist = {
            "case_number": plan.case_number,
            "created_date": plan.created_date.isoformat(),
            "investigation_deadline": plan.investigation_deadline.isoformat(),
            "estimated_hours": plan.estimated_hours,
            "budget_estimate": plan.budget_estimate,
            "legal_theory": plan.legal_theory,
            "summary": {
                "critical_tasks": len(plan.critical_tasks),
                "high_priority_tasks": len(plan.high_priority_tasks),
                "medium_priority_tasks": len(plan.medium_priority_tasks),
                "low_priority_tasks": len(plan.low_priority_tasks)
            },
            "tasks": []
        }
        
        # Add all tasks to checklist
        all_tasks = (plan.critical_tasks + plan.high_priority_tasks + 
                    plan.medium_priority_tasks + plan.low_priority_tasks)
        
        for task in all_tasks:
            task_dict = {
                "id": task.task_id,
                "priority": task.priority,
                "type": task.task_type.value,
                "description": task.description,
                "legal_basis": task.legal_basis.value,
                "deadline": task.deadline.isoformat() if task.deadline else None,
                "questions": task.specific_questions,
                "documents": task.required_documents,
                "status": task.status,
                "estimated_hours": self._estimate_task_hours(task)
            }
            checklist["tasks"].append(task_dict)
        
        # Save checklist
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(checklist, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Investigation checklist exported to: {output_path}")


def main():
    """Demo of legal to factual pipeline."""
    logging.basicConfig(level=logging.INFO)
    
    # Initialize pipeline
    pipeline = LegalToFactualPipeline()
    
    # Sample legal analysis (would come from Legal Authorities system)
    legal_analysis = {
        "constitutional_issues": ["Fourth Amendment violation", "Miranda issues"],
        "elements": {
            "Possession of Controlled Substance": {
                "knowing_possession": "Must prove defendant knowingly possessed",
                "controlled_substance": "Must identify as controlled substance"
            }
        }
    }
    
    # Sample case data
    case_data = {
        "case_number": "24CF001234",
        "charges": ["Possession of Controlled Substance", "Resisting Arrest"],
        "facts_summary": "Traffic stop, search of vehicle, substance found, defendant resisted arrest",
        "witness_list": ["Officer Smith", "Passenger Jane Doe"]
    }
    
    # Create investigation plan
    print("Creating investigation plan...")
    plan = pipeline.create_investigation_plan(legal_analysis, case_data)
    
    print(f"\nInvestigation Plan Created:")
    print(f"Critical tasks: {len(plan.critical_tasks)}")
    print(f"High priority tasks: {len(plan.high_priority_tasks)}")
    print(f"Estimated hours: {plan.estimated_hours}")
    print(f"Budget estimate: ${plan.budget_estimate:,.2f}")
    
    # Export checklist
    checklist_path = Path(f"investigation_plan_{case_data['case_number']}.json")
    pipeline.export_investigation_checklist(plan, checklist_path)
    print(f"Checklist exported to: {checklist_path}")


if __name__ == "__main__":
    main()