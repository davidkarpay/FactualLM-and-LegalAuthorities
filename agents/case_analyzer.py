"""Case Analyzer Agent - Specialized in analyzing case facts and identifying defenses."""

from crewai import Agent, Task
from langchain.tools import Tool
from typing import List, Dict, Any, Optional
import logging
import json

logger = logging.getLogger(__name__)


class CaseAnalyzerAgent:
    """Agent specialized in case analysis, fact pattern matching, and defense identification."""
    
    def __init__(self, llm, memory_manager=None):
        self.llm = llm
        self.memory_manager = memory_manager
        
        self.agent = Agent(
            role='Senior Criminal Defense Strategist',
            goal='Analyze case facts, identify weaknesses in prosecution, and develop winning defense strategies',
            backstory="""You are a veteran criminal defense attorney with 25+ years of trial experience. 
            You've successfully defended hundreds of cases ranging from misdemeanors to serious felonies. 
            Your expertise includes identifying prosecutorial weaknesses, developing creative defense theories, 
            and finding exculpatory evidence. You think like both a prosecutor and defender to anticipate 
            and counter the state's arguments.""",
            verbose=True,
            allow_delegation=True,
            tools=self._create_tools(),
            llm=llm
        )
    
    def _create_tools(self) -> List[Tool]:
        """Create specialized tools for case analysis."""
        tools = []
        
        tools.append(Tool(
            name="analyze_elements",
            description="Break down criminal charges into required elements",
            func=self._analyze_elements
        ))
        
        tools.append(Tool(
            name="identify_defenses",
            description="Identify potential legal and factual defenses",
            func=self._identify_defenses
        ))
        
        tools.append(Tool(
            name="evaluate_evidence",
            description="Evaluate strength and admissibility of evidence",
            func=self._evaluate_evidence
        ))
        
        tools.append(Tool(
            name="find_precedents",
            description="Find similar cases with favorable outcomes",
            func=self._find_precedents
        ))
        
        tools.append(Tool(
            name="assess_witness_credibility",
            description="Analyze potential witness credibility issues",
            func=self._assess_witnesses
        ))
        
        return tools
    
    def _analyze_elements(self, charge: str) -> str:
        """Break down criminal charge into required elements."""
        common_elements = {
            "theft": ["unlawful taking", "property of another", "intent to permanently deprive"],
            "assault": ["intentional act", "causing apprehension or contact", "harmful or offensive"],
            "burglary": ["unlawful entry", "structure or dwelling", "intent to commit crime"],
            "drug_possession": ["knowing possession", "controlled substance", "without authorization"],
            "dui": ["operating vehicle", "under influence", "impairment or BAC over limit"],
            "fraud": ["false representation", "material fact", "intent to deceive", "reliance", "damages"]
        }
        
        charge_lower = charge.lower()
        for crime, elements in common_elements.items():
            if crime in charge_lower:
                return f"Elements of {charge}:\n" + "\n".join([f"- {elem}" for elem in elements])
        
        return f"Elements of {charge} require specific statutory analysis"
    
    def _identify_defenses(self, case_facts: str) -> str:
        """Identify potential defenses based on case facts."""
        defenses = []
        
        # Affirmative defenses
        affirmative = ["self-defense", "defense of others", "necessity", "duress", "entrapment", "insanity"]
        
        # Constitutional defenses
        constitutional = [
            "Fourth Amendment violation (illegal search/seizure)",
            "Fifth Amendment violation (Miranda, self-incrimination)",
            "Sixth Amendment violation (right to counsel, speedy trial)",
            "Due process violation"
        ]
        
        # Evidentiary defenses
        evidentiary = [
            "Insufficient evidence",
            "Lack of probable cause",
            "Chain of custody issues",
            "Unreliable witness testimony",
            "False identification"
        ]
        
        # Procedural defenses
        procedural = [
            "Statute of limitations",
            "Selective prosecution",
            "Prosecutorial misconduct",
            "Double jeopardy"
        ]
        
        analysis = "Potential Defenses Analysis:\n\n"
        
        analysis += "AFFIRMATIVE DEFENSES:\n"
        for defense in affirmative:
            analysis += f"  • {defense}: [Evaluate based on facts]\n"
        
        analysis += "\nCONSTITUTIONAL DEFENSES:\n"
        for defense in constitutional:
            analysis += f"  • {defense}: [Check for violations]\n"
        
        analysis += "\nEVIDENTIARY DEFENSES:\n"
        for defense in evidentiary:
            analysis += f"  • {defense}: [Assess evidence quality]\n"
        
        analysis += "\nPROCEDURAL DEFENSES:\n"
        for defense in procedural:
            analysis += f"  • {defense}: [Review case timeline]\n"
        
        return analysis
    
    def _evaluate_evidence(self, evidence_list: str) -> str:
        """Evaluate the strength and admissibility of evidence."""
        evaluation = "Evidence Evaluation:\n\n"
        
        evaluation += "ADMISSIBILITY ANALYSIS:\n"
        evaluation += "  • Relevance (FRE 401-403)\n"
        evaluation += "  • Hearsay exceptions (FRE 803-807)\n"
        evaluation += "  • Authentication requirements (FRE 901)\n"
        evaluation += "  • Best evidence rule (FRE 1002)\n"
        evaluation += "  • Expert testimony standards (FRE 702)\n\n"
        
        evaluation += "SUPPRESSION OPPORTUNITIES:\n"
        evaluation += "  • Fruit of poisonous tree doctrine\n"
        evaluation += "  • Miranda violations\n"
        evaluation += "  • Illegal search and seizure\n"
        evaluation += "  • Coerced confessions\n\n"
        
        evaluation += "WEIGHT & CREDIBILITY:\n"
        evaluation += "  • Witness bias or motive\n"
        evaluation += "  • Inconsistent statements\n"
        evaluation += "  • Physical evidence chain of custody\n"
        evaluation += "  • Scientific evidence reliability\n"
        
        return evaluation
    
    def _find_precedents(self, case_type: str) -> str:
        """Find similar cases with favorable outcomes."""
        # This would integrate with the legal research database
        return f"Searching for precedents similar to: {case_type}\n[Would query case law database]"
    
    def _assess_witnesses(self, witness_info: str) -> str:
        """Assess potential witness credibility issues."""
        assessment = "Witness Credibility Assessment:\n\n"
        
        assessment += "CREDIBILITY FACTORS:\n"
        assessment += "  • Prior inconsistent statements\n"
        assessment += "  • Criminal history or bias\n"
        assessment += "  • Relationship to parties\n"
        assessment += "  • Opportunity to observe\n"
        assessment += "  • Memory and perception issues\n\n"
        
        assessment += "IMPEACHMENT OPPORTUNITIES:\n"
        assessment += "  • Prior convictions (FRE 609)\n"
        assessment += "  • Character for truthfulness (FRE 608)\n"
        assessment += "  • Prior inconsistent statements (FRE 613)\n"
        assessment += "  • Bias or interest in outcome\n"
        
        return assessment
    
    def create_analysis_task(self, case_data: Dict[str, Any]) -> Task:
        """Create a comprehensive case analysis task."""
        task_description = f"""
        Perform comprehensive case analysis for criminal defense.
        
        Client: {case_data.get('client_name', 'Defendant')}
        Charges: {case_data.get('charges', 'To be specified')}
        
        Case Facts:
        {case_data.get('facts', 'To be provided')}
        
        Evidence:
        {case_data.get('evidence', 'To be catalogued')}
        
        Analysis Required:
        1. Break down each charge into required elements
        2. Identify what prosecution must prove beyond reasonable doubt
        3. Find weaknesses in prosecution's case
        4. Identify all viable defenses (affirmative, constitutional, evidentiary, procedural)
        5. Evaluate evidence for suppression opportunities
        6. Assess witness credibility and impeachment opportunities
        7. Develop alternative theory of the case
        8. Identify necessary investigations or expert witnesses
        9. Calculate sentencing exposure and mitigation factors
        10. Recommend plea vs. trial strategy
        
        Provide a detailed strategic analysis with specific action items.
        """
        
        return Task(
            description=task_description,
            agent=self.agent,
            expected_output="Comprehensive case analysis memo with defense strategy"
        )