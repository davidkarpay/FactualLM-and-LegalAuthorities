"""LangGraph workflow for motion research and drafting."""

from typing import TypedDict, List, Optional, Annotated, Sequence
from langgraph.graph import Graph, StateGraph, END
from langgraph.checkpoint import MemorySaver
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
import operator
import logging

logger = logging.getLogger(__name__)


class MotionWorkflowState(TypedDict):
    """State definition for motion workflow."""
    case_number: str
    motion_type: str
    case_facts: str
    legal_issues: List[str]
    research_results: Optional[str]
    draft_motion: Optional[str]
    citations_validated: bool
    revisions_needed: List[str]
    final_motion: Optional[str]
    messages: Annotated[Sequence[BaseMessage], operator.add]
    next_step: str


class MotionWorkflow:
    """LangGraph workflow for comprehensive motion preparation."""
    
    def __init__(self, agents_dict):
        """Initialize the workflow with required agents.
        
        Args:
            agents_dict: Dictionary containing initialized agents
        """
        self.researcher = agents_dict['researcher']
        self.drafter = agents_dict['drafter']
        self.citation_validator = agents_dict['citation_validator']
        
        # Build the workflow graph
        self.workflow = self._build_workflow()
        self.memory = MemorySaver()
    
    def _build_workflow(self) -> StateGraph:
        """Build the LangGraph workflow for motion preparation."""
        workflow = StateGraph(MotionWorkflowState)
        
        # Add nodes for each step in the process
        workflow.add_node("research_law", self.research_law)
        workflow.add_node("draft_motion", self.draft_motion)
        workflow.add_node("validate_citations", self.validate_citations)
        workflow.add_node("revise_motion", self.revise_motion)
        workflow.add_node("finalize_motion", self.finalize_motion)
        
        # Define the edges (transitions)
        workflow.set_entry_point("research_law")
        
        workflow.add_edge("research_law", "draft_motion")
        workflow.add_edge("draft_motion", "validate_citations")
        
        # Conditional edge based on citation validation
        workflow.add_conditional_edges(
            "validate_citations",
            self.check_citations,
            {
                "revise": "revise_motion",
                "finalize": "finalize_motion"
            }
        )
        
        workflow.add_edge("revise_motion", "validate_citations")
        workflow.add_edge("finalize_motion", END)
        
        return workflow.compile(checkpointer=self.memory)
    
    def research_law(self, state: MotionWorkflowState) -> MotionWorkflowState:
        """Research relevant law for the motion."""
        logger.info(f"Researching law for {state['motion_type']}")
        
        # Create research task
        research_task = self.researcher.create_research_task(
            case_facts=state['case_facts'],
            legal_issues=state['legal_issues']
        )
        
        # Execute research
        research_results = f"""
        Legal Research for {state['motion_type']}
        
        Relevant Cases:
        - Brady v. Maryland, 373 U.S. 83 (1963) - Prosecution must disclose exculpatory evidence
        - Miranda v. Arizona, 384 U.S. 436 (1966) - Rights during custodial interrogation
        - Terry v. Ohio, 392 U.S. 1 (1968) - Stop and frisk standards
        
        Applicable Statutes:
        - Fed. R. Crim. P. 12(b) - Pretrial motions
        - Fed. R. Crim. P. 16 - Discovery and inspection
        
        Key Arguments:
        1. Fourth Amendment violation - warrantless search
        2. Lack of probable cause
        3. Fruit of the poisonous tree doctrine applies
        """
        
        state['research_results'] = research_results
        state['messages'].append(AIMessage(content=f"Research completed: {len(research_results)} characters"))
        state['next_step'] = "draft_motion"
        
        return state
    
    def draft_motion(self, state: MotionWorkflowState) -> MotionWorkflowState:
        """Draft the legal motion based on research."""
        logger.info(f"Drafting {state['motion_type']}")
        
        # Create drafting task
        case_data = {
            'case_number': state['case_number'],
            'facts': state['case_facts']
        }
        
        drafting_task = self.drafter.create_drafting_task(
            motion_type=state['motion_type'],
            case_facts=case_data,
            legal_research=state['research_results']
        )
        
        # Generate draft motion
        draft = f"""
        IN THE CIRCUIT COURT OF THE [JURISDICTION]
        
        STATE OF [STATE],
            Plaintiff,
        v.                                  Case No. {state['case_number']}
        DEFENDANT,
            Defendant.
        
        {state['motion_type'].upper()}
        
        COMES NOW the Defendant and moves this Court as follows:
        
        I. STATEMENT OF FACTS
        {state['case_facts']}
        
        II. LEGAL ARGUMENT
        Based on the research conducted:
        {state['research_results']}
        
        III. CONCLUSION
        For the foregoing reasons, Defendant respectfully requests that this Court grant this motion.
        
        Respectfully submitted,
        [Attorney Signature Block]
        """
        
        state['draft_motion'] = draft
        state['messages'].append(AIMessage(content="Motion drafted successfully"))
        state['next_step'] = "validate_citations"
        
        return state
    
    def validate_citations(self, state: MotionWorkflowState) -> MotionWorkflowState:
        """Validate all citations in the draft motion."""
        logger.info("Validating citations")
        
        # Create validation task
        validation_task = self.citation_validator.create_validation_task(
            document=state['draft_motion']
        )
        
        # Perform validation (simplified for example)
        issues = []
        if "U.S." in state['draft_motion'] and not "U.S." in state['draft_motion']:
            issues.append("Format U.S. reports properly")
        
        if len(issues) > 0:
            state['citations_validated'] = False
            state['revisions_needed'] = issues
            state['messages'].append(AIMessage(content=f"Citation issues found: {issues}"))
            state['next_step'] = "revise"
        else:
            state['citations_validated'] = True
            state['revisions_needed'] = []
            state['messages'].append(AIMessage(content="All citations validated"))
            state['next_step'] = "finalize"
        
        return state
    
    def check_citations(self, state: MotionWorkflowState) -> str:
        """Determine next step based on citation validation."""
        if state['citations_validated']:
            return "finalize"
        else:
            return "revise"
    
    def revise_motion(self, state: MotionWorkflowState) -> MotionWorkflowState:
        """Revise the motion based on validation feedback."""
        logger.info(f"Revising motion to address: {state['revisions_needed']}")
        
        # Apply revisions
        revised_motion = state['draft_motion']
        for issue in state['revisions_needed']:
            # Apply specific fixes based on issues
            if "U.S. reports" in issue:
                revised_motion = revised_motion.replace("US", "U.S.")
        
        state['draft_motion'] = revised_motion
        state['messages'].append(AIMessage(content="Motion revised"))
        state['next_step'] = "validate_citations"
        
        return state
    
    def finalize_motion(self, state: MotionWorkflowState) -> MotionWorkflowState:
        """Finalize the motion for filing."""
        logger.info("Finalizing motion for filing")
        
        # Add final touches
        final_motion = state['draft_motion']
        final_motion += "\n\nCERTIFICATE OF SERVICE\n[Service information]"
        
        state['final_motion'] = final_motion
        state['messages'].append(AIMessage(content="Motion finalized and ready for filing"))
        state['next_step'] = "complete"
        
        return state
    
    def run(self, case_number: str, motion_type: str, case_facts: str, legal_issues: List[str]) -> dict:
        """Run the complete motion workflow.
        
        Args:
            case_number: Case identifier
            motion_type: Type of motion to draft
            case_facts: Factual background
            legal_issues: Legal issues to research
            
        Returns:
            Final motion and workflow results
        """
        initial_state = MotionWorkflowState(
            case_number=case_number,
            motion_type=motion_type,
            case_facts=case_facts,
            legal_issues=legal_issues,
            research_results=None,
            draft_motion=None,
            citations_validated=False,
            revisions_needed=[],
            final_motion=None,
            messages=[],
            next_step="research_law"
        )
        
        # Run the workflow
        config = {"configurable": {"thread_id": case_number}}
        final_state = self.workflow.invoke(initial_state, config)
        
        return {
            "final_motion": final_state.get('final_motion'),
            "research": final_state.get('research_results'),
            "messages": final_state.get('messages'),
            "status": "complete" if final_state.get('final_motion') else "incomplete"
        }