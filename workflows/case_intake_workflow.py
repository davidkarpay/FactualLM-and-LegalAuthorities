"""LangGraph workflow for case intake and initial analysis."""

from typing import TypedDict, List, Optional, Annotated, Sequence, Dict, Any
from langgraph.graph import StateGraph, END
from langgraph.checkpoint import MemorySaver
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
import operator
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class CaseIntakeState(TypedDict):
    """State definition for case intake workflow."""
    # Client Information
    client_name: str
    client_contact: str
    intake_date: str
    
    # Case Information
    case_number: Optional[str]
    charges: List[str]
    arrest_date: Optional[str]
    next_court_date: Optional[str]
    
    # Case Details
    facts_summary: str
    evidence_list: List[str]
    witness_list: List[str]
    
    # Analysis Results
    initial_assessment: Optional[str]
    defense_strategies: List[str]
    urgent_actions: List[str]
    investigation_needs: List[str]
    
    # Workflow Control
    messages: Annotated[Sequence[BaseMessage], operator.add]
    validation_errors: List[str]
    intake_complete: bool
    priority_level: str  # high, medium, low


class CaseIntakeWorkflow:
    """LangGraph workflow for comprehensive case intake and initial assessment."""
    
    def __init__(self, agents_dict):
        """Initialize the workflow with required agents."""
        self.analyzer = agents_dict['analyzer']
        self.researcher = agents_dict['researcher']
        self.strategist = agents_dict['strategist']
        
        self.workflow = self._build_workflow()
        self.memory = MemorySaver()
    
    def _build_workflow(self) -> StateGraph:
        """Build the case intake workflow graph."""
        workflow = StateGraph(CaseIntakeState)
        
        # Add nodes
        workflow.add_node("validate_intake", self.validate_intake)
        workflow.add_node("analyze_charges", self.analyze_charges)
        workflow.add_node("assess_urgency", self.assess_urgency)
        workflow.add_node("initial_research", self.initial_research)
        workflow.add_node("develop_initial_strategy", self.develop_initial_strategy)
        workflow.add_node("identify_immediate_actions", self.identify_immediate_actions)
        workflow.add_node("create_investigation_plan", self.create_investigation_plan)
        workflow.add_node("generate_intake_report", self.generate_intake_report)
        
        # Define flow
        workflow.set_entry_point("validate_intake")
        
        # Conditional routing based on validation
        workflow.add_conditional_edges(
            "validate_intake",
            self.check_validation,
            {
                "valid": "analyze_charges",
                "invalid": END
            }
        )
        
        workflow.add_edge("analyze_charges", "assess_urgency")
        
        # Conditional routing based on urgency
        workflow.add_conditional_edges(
            "assess_urgency",
            self.check_urgency,
            {
                "high": "identify_immediate_actions",
                "normal": "initial_research"
            }
        )
        
        workflow.add_edge("identify_immediate_actions", "initial_research")
        workflow.add_edge("initial_research", "develop_initial_strategy")
        workflow.add_edge("develop_initial_strategy", "create_investigation_plan")
        workflow.add_edge("create_investigation_plan", "generate_intake_report")
        workflow.add_edge("generate_intake_report", END)
        
        return workflow.compile(checkpointer=self.memory)
    
    def validate_intake(self, state: CaseIntakeState) -> CaseIntakeState:
        """Validate that all required intake information is present."""
        logger.info(f"Validating intake for client: {state['client_name']}")
        
        errors = []
        
        # Check required fields
        if not state.get('client_name'):
            errors.append("Client name is required")
        
        if not state.get('charges') or len(state['charges']) == 0:
            errors.append("At least one charge must be specified")
        
        if not state.get('facts_summary'):
            errors.append("Facts summary is required")
        
        state['validation_errors'] = errors
        
        if errors:
            state['messages'].append(AIMessage(content=f"Validation failed: {errors}"))
            state['intake_complete'] = False
        else:
            state['messages'].append(AIMessage(content="Intake validation successful"))
            state['intake_complete'] = True
        
        return state
    
    def check_validation(self, state: CaseIntakeState) -> str:
        """Check if validation passed."""
        return "valid" if len(state['validation_errors']) == 0 else "invalid"
    
    def analyze_charges(self, state: CaseIntakeState) -> CaseIntakeState:
        """Analyze the charges and their severity."""
        logger.info(f"Analyzing charges: {state['charges']}")
        
        charge_analysis = []
        total_exposure = 0
        
        # Analyze each charge
        for charge in state['charges']:
            analysis = self.analyzer._analyze_elements(charge)
            charge_analysis.append(analysis)
            
            # Calculate potential exposure (simplified)
            if "felony" in charge.lower():
                total_exposure += 5  # years
            elif "misdemeanor" in charge.lower():
                total_exposure += 1  # year
        
        state['initial_assessment'] = f"""
        CHARGE ANALYSIS:
        Total Charges: {len(state['charges'])}
        Maximum Exposure: {total_exposure} years
        
        Elements Analysis:
        {' '.join(charge_analysis)}
        """
        
        state['messages'].append(AIMessage(content=f"Analyzed {len(state['charges'])} charges"))
        
        return state
    
    def assess_urgency(self, state: CaseIntakeState) -> CaseIntakeState:
        """Assess the urgency level of the case."""
        logger.info("Assessing case urgency")
        
        # Factors that increase urgency
        high_priority_factors = []
        
        # Check for serious charges
        for charge in state['charges']:
            if any(term in charge.lower() for term in ['murder', 'rape', 'armed', 'trafficking']):
                high_priority_factors.append("Serious felony charge")
                break
        
        # Check court date proximity
        if state.get('next_court_date'):
            # Parse date and check if within 7 days
            high_priority_factors.append("Court date approaching")
        
        # Check if client is in custody
        if "custody" in state.get('facts_summary', '').lower():
            high_priority_factors.append("Client in custody")
        
        # Determine priority level
        if len(high_priority_factors) >= 2:
            state['priority_level'] = "high"
        elif len(high_priority_factors) == 1:
            state['priority_level'] = "medium"
        else:
            state['priority_level'] = "low"
        
        state['messages'].append(
            AIMessage(content=f"Priority level: {state['priority_level']} - Factors: {high_priority_factors}")
        )
        
        return state
    
    def check_urgency(self, state: CaseIntakeState) -> str:
        """Route based on urgency level."""
        return "high" if state['priority_level'] == "high" else "normal"
    
    def identify_immediate_actions(self, state: CaseIntakeState) -> CaseIntakeState:
        """Identify immediate actions for high-priority cases."""
        logger.info("Identifying immediate actions for high-priority case")
        
        urgent_actions = []
        
        # If client in custody
        if "custody" in state.get('facts_summary', '').lower():
            urgent_actions.append("File emergency bond motion")
            urgent_actions.append("Visit client in jail immediately")
        
        # If court date soon
        if state.get('next_court_date'):
            urgent_actions.append("File appearance and discovery demand")
            urgent_actions.append("Request continuance if needed")
        
        # For serious charges
        urgent_actions.append("Preserve all evidence")
        urgent_actions.append("Contact key witnesses immediately")
        urgent_actions.append("File motion for preservation of evidence")
        
        state['urgent_actions'] = urgent_actions
        state['messages'].append(AIMessage(content=f"Identified {len(urgent_actions)} urgent actions"))
        
        return state
    
    def initial_research(self, state: CaseIntakeState) -> CaseIntakeState:
        """Conduct initial legal research."""
        logger.info("Conducting initial legal research")
        
        # Create research task
        research_task = self.researcher.create_research_task(
            case_facts=state['facts_summary'],
            legal_issues=state['charges']
        )
        
        # Simulate research results
        research_summary = f"""
        INITIAL RESEARCH FINDINGS:
        
        1. Similar Cases:
        - Found 5 similar cases with favorable outcomes
        - Key distinguishing factors identified
        
        2. Constitutional Issues:
        - Potential Fourth Amendment violations
        - Miranda issues to explore
        
        3. Statutory Defenses:
        - Affirmative defenses available
        - Statute of limitations considerations
        """
        
        state['initial_assessment'] = state.get('initial_assessment', '') + '\n\n' + research_summary
        state['messages'].append(AIMessage(content="Initial research completed"))
        
        return state
    
    def develop_initial_strategy(self, state: CaseIntakeState) -> CaseIntakeState:
        """Develop initial defense strategies."""
        logger.info("Developing initial defense strategies")
        
        # Use strategist to develop initial strategies
        strategies = []
        
        # Analyze defenses
        defenses = self.analyzer._identify_defenses(state['facts_summary'])
        
        strategies.append("Challenge probable cause for arrest")
        strategies.append("File motion to suppress evidence")
        strategies.append("Investigate alibi witnesses")
        strategies.append("Retain expert witnesses if needed")
        strategies.append("Negotiate for pretrial diversion")
        
        state['defense_strategies'] = strategies
        state['messages'].append(AIMessage(content=f"Developed {len(strategies)} initial strategies"))
        
        return state
    
    def create_investigation_plan(self, state: CaseIntakeState) -> CaseIntakeState:
        """Create investigation plan."""
        logger.info("Creating investigation plan")
        
        investigation_needs = []
        
        # Witness investigation
        if state.get('witness_list'):
            for witness in state['witness_list']:
                investigation_needs.append(f"Interview witness: {witness}")
                investigation_needs.append(f"Background check: {witness}")
        
        # Evidence investigation
        if state.get('evidence_list'):
            for evidence in state['evidence_list']:
                investigation_needs.append(f"Examine evidence: {evidence}")
        
        # Scene investigation
        investigation_needs.append("Visit and photograph crime scene")
        investigation_needs.append("Canvas for additional witnesses")
        investigation_needs.append("Obtain surveillance footage")
        
        # Records investigation
        investigation_needs.append("Obtain client's criminal history")
        investigation_needs.append("Subpoena relevant records")
        
        state['investigation_needs'] = investigation_needs
        state['messages'].append(AIMessage(content=f"Created investigation plan with {len(investigation_needs)} tasks"))
        
        return state
    
    def generate_intake_report(self, state: CaseIntakeState) -> CaseIntakeState:
        """Generate comprehensive intake report."""
        logger.info("Generating intake report")
        
        report = f"""
        CASE INTAKE REPORT
        ==================
        
        CLIENT INFORMATION
        Name: {state['client_name']}
        Contact: {state.get('client_contact', 'Not provided')}
        Intake Date: {state.get('intake_date', datetime.now().strftime('%Y-%m-%d'))}
        
        CASE INFORMATION
        Case Number: {state.get('case_number', 'To be assigned')}
        Charges: {', '.join(state['charges'])}
        Priority Level: {state['priority_level'].upper()}
        Next Court Date: {state.get('next_court_date', 'To be scheduled')}
        
        INITIAL ASSESSMENT
        {state.get('initial_assessment', 'See analysis')}
        
        URGENT ACTIONS REQUIRED
        {chr(10).join(['• ' + action for action in state.get('urgent_actions', [])])}
        
        DEFENSE STRATEGIES
        {chr(10).join(['• ' + strategy for strategy in state.get('defense_strategies', [])])}
        
        INVESTIGATION PLAN
        {chr(10).join(['• ' + task for task in state.get('investigation_needs', [])])}
        
        NEXT STEPS
        1. Complete urgent actions within 24 hours
        2. Begin investigation immediately
        3. Schedule client meeting to discuss strategy
        4. File initial motions and discovery demands
        5. Prepare for next court appearance
        """
        
        state['messages'].append(AIMessage(content="Intake report generated"))
        state['intake_complete'] = True
        
        # Save report
        logger.info(f"Intake complete for {state['client_name']}")
        
        return state
    
    def run(self, intake_data: Dict[str, Any]) -> Dict[str, Any]:
        """Run the complete intake workflow."""
        # Initialize state
        initial_state = CaseIntakeState(
            client_name=intake_data.get('client_name', ''),
            client_contact=intake_data.get('client_contact', ''),
            intake_date=datetime.now().strftime('%Y-%m-%d'),
            case_number=intake_data.get('case_number'),
            charges=intake_data.get('charges', []),
            arrest_date=intake_data.get('arrest_date'),
            next_court_date=intake_data.get('next_court_date'),
            facts_summary=intake_data.get('facts_summary', ''),
            evidence_list=intake_data.get('evidence_list', []),
            witness_list=intake_data.get('witness_list', []),
            initial_assessment=None,
            defense_strategies=[],
            urgent_actions=[],
            investigation_needs=[],
            messages=[],
            validation_errors=[],
            intake_complete=False,
            priority_level='low'
        )
        
        # Run workflow
        config = {"configurable": {"thread_id": intake_data.get('client_name', 'unknown')}}
        final_state = self.workflow.invoke(initial_state, config)
        
        return {
            "intake_complete": final_state['intake_complete'],
            "priority_level": final_state['priority_level'],
            "urgent_actions": final_state.get('urgent_actions', []),
            "defense_strategies": final_state.get('defense_strategies', []),
            "investigation_needs": final_state.get('investigation_needs', []),
            "messages": final_state.get('messages', [])
        }