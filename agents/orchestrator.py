"""Main orchestrator for CrewAI legal team coordination."""

from crewai import Crew, Process
from typing import Dict, Any, List, Optional
import logging
from datetime import datetime
import os
from dotenv import load_dotenv

from .legal_researcher import LegalResearcherAgent
from .case_analyzer import CaseAnalyzerAgent
from .motion_drafter import MotionDrafterAgent
from .strategy_advisor import StrategyAdvisorAgent
from .citation_validator import CitationValidatorAgent

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)


class LegalTeamOrchestrator:
    """Orchestrates the legal AI team for comprehensive case handling."""
    
    def __init__(self, llm_provider="openai", vector_store=None, memory_manager=None):
        """Initialize the legal team orchestrator.
        
        Args:
            llm_provider: LLM provider to use (openai, anthropic, local)
            vector_store: Vector database for case law storage
            memory_manager: Langroid memory manager for case memory
        """
        self.llm = self._initialize_llm(llm_provider)
        self.vector_store = vector_store
        self.memory_manager = memory_manager
        
        # Initialize all agents
        self.researcher = LegalResearcherAgent(self.llm, vector_store)
        self.analyzer = CaseAnalyzerAgent(self.llm, memory_manager)
        self.drafter = MotionDrafterAgent(self.llm)
        self.strategist = StrategyAdvisorAgent(self.llm, memory_manager)
        self.citation_validator = CitationValidatorAgent(self.llm)
        
        # Create the crew
        self.crew = self._create_crew()
        
        logger.info("Legal Team Orchestrator initialized successfully")
    
    def _initialize_llm(self, provider: str):
        """Initialize the LLM based on provider."""
        if provider == "openai":
            from langchain_openai import ChatOpenAI
            return ChatOpenAI(
                model="gpt-4-turbo-preview",
                temperature=0.3,
                api_key=os.getenv("OPENAI_API_KEY")
            )
        elif provider == "anthropic":
            from langchain_anthropic import ChatAnthropic
            return ChatAnthropic(
                model="claude-3-opus-20240229",
                temperature=0.3,
                api_key=os.getenv("ANTHROPIC_API_KEY")
            )
        else:
            # Local LLM setup
            from langchain_community.llms import Ollama
            return Ollama(model="llama2:70b")
    
    def _create_crew(self) -> Crew:
        """Create the CrewAI crew with all agents."""
        return Crew(
            agents=[
                self.researcher.agent,
                self.analyzer.agent,
                self.strategist.agent,
                self.drafter.agent,
                self.citation_validator.agent
            ],
            process=Process.sequential,  # Can also use Process.hierarchical
            verbose=True,
            memory=True,  # Enable crew memory
        )
    
    def handle_new_case(self, case_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle a new criminal defense case from intake to strategy.
        
        Args:
            case_data: Dictionary containing case information
            
        Returns:
            Dictionary with analysis results and recommendations
        """
        logger.info(f"Starting new case analysis: {case_data.get('case_number', 'Unknown')}")
        
        try:
            # Create tasks for each agent
            research_task = self.researcher.create_research_task(
                case_facts=case_data.get('facts', ''),
                legal_issues=case_data.get('issues', [])
            )
            
            analysis_task = self.analyzer.create_analysis_task(case_data)
            
            strategy_task = self.strategist.create_strategy_task(
                case_data=case_data,
                research_results="[Will be provided by researcher]",
                analysis_results="[Will be provided by analyzer]"
            )
            
            # Execute the crew workflow
            result = self.crew.kickoff(inputs=case_data)
            
            # Store in memory if available
            if self.memory_manager:
                self.memory_manager.store_case(case_data['case_number'], result)
            
            return {
                "status": "success",
                "case_number": case_data.get('case_number'),
                "timestamp": datetime.now().isoformat(),
                "results": result,
                "next_steps": self._generate_next_steps(result)
            }
            
        except Exception as e:
            logger.error(f"Error handling case: {str(e)}")
            return {
                "status": "error",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
    
    def draft_motion(self, motion_type: str, case_data: Dict[str, Any]) -> Dict[str, Any]:
        """Draft a specific legal motion.
        
        Args:
            motion_type: Type of motion to draft
            case_data: Case information and facts
            
        Returns:
            Dictionary with drafted motion
        """
        logger.info(f"Drafting {motion_type} motion")
        
        try:
            # First, research relevant law
            research_task = self.researcher.create_research_task(
                case_facts=case_data.get('facts', ''),
                legal_issues=[motion_type]
            )
            
            # Then draft the motion
            drafting_task = self.drafter.create_drafting_task(
                motion_type=motion_type,
                case_facts=case_data,
                legal_research="[Research will be provided]"
            )
            
            # Validate citations
            validation_task = self.citation_validator.create_validation_task(
                document="[Motion will be provided]"
            )
            
            # Create a specialized crew for motion drafting
            motion_crew = Crew(
                agents=[
                    self.researcher.agent,
                    self.drafter.agent,
                    self.citation_validator.agent
                ],
                tasks=[research_task, drafting_task, validation_task],
                process=Process.sequential,
                verbose=True
            )
            
            result = motion_crew.kickoff(inputs=case_data)
            
            return {
                "status": "success",
                "motion_type": motion_type,
                "document": result,
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error drafting motion: {str(e)}")
            return {
                "status": "error",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }
    
    def analyze_discovery(self, discovery_materials: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze discovery materials for a case.
        
        Args:
            discovery_materials: List of discovery documents and evidence
            
        Returns:
            Analysis results with findings and recommendations
        """
        logger.info(f"Analyzing {len(discovery_materials)} discovery items")
        
        # Create specialized tasks for discovery analysis
        analysis_results = []
        
        for material in discovery_materials:
            if material['type'] == 'witness_statement':
                # Analyze for credibility and inconsistencies
                analysis_results.append(
                    self.analyzer._assess_witnesses(material['content'])
                )
            elif material['type'] == 'evidence':
                # Evaluate admissibility and suppression opportunities
                analysis_results.append(
                    self.analyzer._evaluate_evidence(material['content'])
                )
        
        return {
            "status": "success",
            "total_items": len(discovery_materials),
            "analysis": analysis_results,
            "summary": self._summarize_discovery(analysis_results),
            "timestamp": datetime.now().isoformat()
        }
    
    def _generate_next_steps(self, analysis_results: Any) -> List[str]:
        """Generate recommended next steps based on analysis."""
        next_steps = [
            "Review analysis with client",
            "File necessary pretrial motions",
            "Conduct additional investigation if needed",
            "Prepare witness interviews",
            "Develop trial strategy",
            "Consider plea negotiations if appropriate"
        ]
        return next_steps
    
    def _summarize_discovery(self, analysis_results: List[str]) -> str:
        """Summarize discovery analysis findings."""
        return "Discovery analysis complete. Key findings identified for case strategy."


def main():
    """Main entry point for the orchestrator."""
    orchestrator = LegalTeamOrchestrator()
    
    # Example case handling
    sample_case = {
        "case_number": "2024-CR-001234",
        "client_name": "John Doe",
        "charges": ["Possession of Controlled Substance", "Resisting Arrest"],
        "facts": "Client was stopped for traffic violation. Officer claimed to smell marijuana. Search revealed small amount of substance.",
        "issues": ["Fourth Amendment violation", "Lack of probable cause", "Chain of custody"]
    }
    
    result = orchestrator.handle_new_case(sample_case)
    logger.info(f"Case handling complete: {result}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()