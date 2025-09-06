"""Strategy Advisor Agent - Specialized in case strategy and tactical decisions."""

from crewai import Agent, Task
from langchain.tools import Tool
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)


class StrategyAdvisorAgent:
    """Agent specialized in developing case strategies and tactical recommendations."""
    
    def __init__(self, llm, memory_manager=None):
        self.llm = llm
        self.memory_manager = memory_manager
        
        self.agent = Agent(
            role='Chief Defense Strategist',
            goal='Develop winning case strategies and guide tactical decisions throughout the case lifecycle',
            backstory="""You are a master strategist with 30+ years of criminal defense experience. 
            You've tried hundreds of cases and understand the chess game of criminal litigation. 
            You excel at reading prosecutors, judges, and juries. You know when to fight, 
            when to negotiate, and how to position cases for the best possible outcome. 
            Your strategic insights have saved countless clients from conviction.""",
            verbose=True,
            allow_delegation=True,
            tools=self._create_tools(),
            llm=llm
        )
    
    def _create_tools(self) -> List[Tool]:
        """Create specialized tools for strategic planning."""
        tools = []
        
        tools.append(Tool(
            name="evaluate_trial_vs_plea",
            description="Evaluate whether to proceed to trial or negotiate plea",
            func=self._evaluate_trial_vs_plea
        ))
        
        tools.append(Tool(
            name="develop_theory_of_case",
            description="Develop compelling theory of the case",
            func=self._develop_theory
        ))
        
        tools.append(Tool(
            name="jury_selection_strategy",
            description="Develop jury selection strategy",
            func=self._jury_strategy
        ))
        
        tools.append(Tool(
            name="negotiation_strategy",
            description="Develop plea negotiation strategy",
            func=self._negotiation_strategy
        ))
        
        tools.append(Tool(
            name="calculate_sentencing_exposure",
            description="Calculate potential sentencing exposure",
            func=self._calculate_exposure
        ))
        
        return tools
    
    def _evaluate_trial_vs_plea(self, case_factors: Dict[str, Any]) -> str:
        """Evaluate whether to recommend trial or plea negotiation."""
        evaluation = """
TRIAL VS. PLEA EVALUATION

FACTORS FAVORING TRIAL:
• Strong suppression issues
• Weak prosecution witnesses
• Sympathetic defendant
• No criminal history
• Strong alibi or defense
• Favorable jury pool
• Light sentencing exposure

FACTORS FAVORING PLEA:
• Strong physical evidence
• Multiple credible witnesses
• Serious charges with mandatory minimums
• Extensive criminal history
• Co-defendant cooperation
• Unfavorable pretrial rulings
• Risk-averse client

RECOMMENDATION: [Based on specific case factors]
        """
        return evaluation
    
    def _develop_theory(self, case_facts: str) -> str:
        """Develop a compelling theory of the case."""
        theory_template = """
THEORY OF CASE DEVELOPMENT

PROSECUTION'S THEORY:
[Anticipated prosecution narrative]

DEFENSE THEORIES (in order of strength):

1. FACTUAL INNOCENCE
   - Client didn't commit the act
   - Mistaken identity
   - False accusation
   - Alibi

2. LEGAL INNOCENCE
   - Act doesn't constitute crime
   - Missing element of offense
   - Justification/excuse

3. REASONABLE DOUBT
   - Prosecution can't prove case
   - Conflicting evidence
   - Credibility issues

4. MITIGATION
   - Diminished culpability
   - Mental health issues
   - Coercion/duress

RECOMMENDED THEME:
[One sentence theme that resonates with jury]

SUPPORTING NARRATIVE:
[3-5 paragraph story that supports theme]
        """
        return theory_template
    
    def _jury_strategy(self, demographics: str) -> str:
        """Develop jury selection strategy."""
        strategy = """
JURY SELECTION STRATEGY

IDEAL JUROR PROFILE:
• Education level
• Life experiences
• Attitudes toward law enforcement
• Understanding of reasonable doubt
• Ability to follow complex arguments

VOIR DIRE THEMES:
• Presumption of innocence
• Burden of proof
• Right to remain silent
• Scrutiny of police conduct

CHALLENGE PRIORITIES:
1. Pro-prosecution bias
2. Law enforcement connections
3. Crime victims
4. Inability to consider defenses
5. Death penalty supporters (if applicable)

STRIKE STRATEGY:
[Peremptory and cause challenge plan]
        """
        return strategy
    
    def _negotiation_strategy(self, case_strength: str) -> str:
        """Develop plea negotiation strategy."""
        negotiation = """
PLEA NEGOTIATION STRATEGY

OPENING POSITION:
• Dismissal or diversion program
• Present weaknesses in state's case
• Highlight mitigation factors

FALLBACK POSITIONS:
1. Reduced charges
2. No jail/prison time
3. Minimal incarceration
4. Alternative sentencing

LEVERAGE POINTS:
• Cost of trial to state
• Witness availability issues
• Evidentiary problems
• Victim cooperation
• Speedy trial demands

TIMING CONSIDERATIONS:
• Pre-indictment negotiations
• Post-discovery revelations
• Eve of trial pressure

RED LINES:
[Non-negotiable terms client won't accept]
        """
        return negotiation
    
    def _calculate_exposure(self, charges: List[str]) -> str:
        """Calculate potential sentencing exposure."""
        calculation = """
SENTENCING EXPOSURE ANALYSIS

STATUTORY RANGES:
[List each charge and sentencing range]

GUIDELINES CALCULATION:
• Base offense level
• Specific offense characteristics
• Adjustments
• Criminal history category
• Guideline range

MANDATORY MINIMUMS:
[Any applicable mandatory sentences]

ENHANCEMENTS:
• Firearm enhancement
• Drug quantity
• Loss amount
• Victim related

MITIGATION FACTORS:
• First offender
• Minor role
• Acceptance of responsibility
• Cooperation

LIKELY SENTENCE RANGE:
Best case: [X months/years]
Likely case: [Y months/years]
Worst case: [Z months/years]
        """
        return calculation
    
    def create_strategy_task(self, case_data: Dict[str, Any], research_results: str, analysis_results: str) -> Task:
        """Create a comprehensive strategy development task."""
        task_description = f"""
        Develop comprehensive defense strategy for criminal case.
        
        Case Information:
        {case_data}
        
        Legal Research Results:
        {research_results}
        
        Case Analysis Results:
        {analysis_results}
        
        Strategic Planning Required:
        1. Evaluate strength of prosecution's case (1-10 scale)
        2. Identify best defense theory and theme
        3. Recommend trial vs. plea strategy
        4. If trial: Develop complete trial strategy including:
           - Jury selection approach
           - Opening statement themes
           - Cross-examination priorities
           - Expert witness needs
           - Closing argument structure
        5. If plea: Develop negotiation strategy including:
           - Opening position
           - Acceptable outcomes
           - Leverage points
           - Timing considerations
        6. Calculate realistic sentencing exposure
        7. Identify investigation priorities
        8. Timeline and milestones
        9. Resource requirements
        10. Risk assessment and contingency plans
        
        Provide actionable strategic recommendations with specific next steps.
        """
        
        return Task(
            description=task_description,
            agent=self.agent,
            expected_output="Comprehensive strategic plan with specific recommendations"
        )