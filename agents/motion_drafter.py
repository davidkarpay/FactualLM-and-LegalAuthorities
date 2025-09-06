"""Motion Drafter Agent - Specialized in drafting legal motions and briefs."""

from crewai import Agent, Task
from langchain.tools import Tool
from typing import List, Dict, Any
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class MotionDrafterAgent:
    """Agent specialized in drafting legal motions, briefs, and court documents."""
    
    def __init__(self, llm, template_manager=None):
        self.llm = llm
        self.template_manager = template_manager
        
        self.agent = Agent(
            role='Expert Legal Writer and Motion Specialist',
            goal='Draft compelling, legally sound motions and briefs that win cases',
            backstory="""You are a distinguished legal writer with expertise in criminal defense motions. 
            You've authored hundreds of successful motions including suppression motions, dismissal motions, 
            and appellate briefs. Your writing is clear, persuasive, and meticulously cited. 
            You understand how to frame legal arguments to resonate with judges and create compelling 
            narratives that support your client's position.""",
            verbose=True,
            allow_delegation=False,
            tools=self._create_tools(),
            llm=llm
        )
    
    def _create_tools(self) -> List[Tool]:
        """Create specialized tools for motion drafting."""
        tools = []
        
        tools.append(Tool(
            name="draft_motion_to_suppress",
            description="Draft a motion to suppress evidence",
            func=self._draft_suppression_motion
        ))
        
        tools.append(Tool(
            name="draft_motion_to_dismiss",
            description="Draft a motion to dismiss charges",
            func=self._draft_dismissal_motion
        ))
        
        tools.append(Tool(
            name="draft_discovery_motion",
            description="Draft discovery motions and requests",
            func=self._draft_discovery_motion
        ))
        
        tools.append(Tool(
            name="draft_pretrial_motion",
            description="Draft pretrial motions",
            func=self._draft_pretrial_motion
        ))
        
        tools.append(Tool(
            name="format_citations",
            description="Format legal citations in Bluebook style",
            func=self._format_citations
        ))
        
        return tools
    
    def _draft_suppression_motion(self, case_info: Dict[str, Any]) -> str:
        """Draft a motion to suppress evidence."""
        template = """
[COURT HEADER]

[CASE CAPTION]

MOTION TO SUPPRESS EVIDENCE

COMES NOW the Defendant, by and through undersigned counsel, and respectfully moves this 
Honorable Court to suppress evidence obtained in violation of the Defendant's constitutional 
rights, and in support thereof states:

I. STATEMENT OF FACTS
{facts}

II. ARGUMENT

A. THE EVIDENCE WAS OBTAINED IN VIOLATION OF THE FOURTH AMENDMENT
{fourth_amendment_argument}

B. THE EVIDENCE MUST BE SUPPRESSED AS FRUIT OF THE POISONOUS TREE
{fruit_doctrine_argument}

C. NO EXCEPTION TO THE EXCLUSIONARY RULE APPLIES
{exceptions_argument}

III. CONCLUSION

For the foregoing reasons, Defendant respectfully requests that this Court grant this Motion 
to Suppress and exclude all evidence obtained as a result of the constitutional violations 
described herein.

Respectfully submitted,

[SIGNATURE BLOCK]

CERTIFICATE OF SERVICE
{certificate}
        """
        
        return template.format(
            facts=case_info.get('facts', '[Insert detailed factual background]'),
            fourth_amendment_argument=case_info.get('fourth_amendment', '[Develop Fourth Amendment violation argument]'),
            fruit_doctrine_argument=case_info.get('fruit_doctrine', '[Explain fruit of poisonous tree doctrine application]'),
            exceptions_argument=case_info.get('exceptions', '[Address and distinguish any potential exceptions]'),
            certificate=f"I hereby certify that a true and correct copy of the foregoing was served upon all parties on {datetime.now().strftime('%B %d, %Y')}"
        )
    
    def _draft_dismissal_motion(self, grounds: str) -> str:
        """Draft a motion to dismiss charges."""
        template = """
MOTION TO DISMISS

COMES NOW the Defendant and moves to dismiss the charges in this case on the following grounds:

I. LEGAL STANDARD
A motion to dismiss may be granted when the indictment/information is defective, 
the court lacks jurisdiction, or the prosecution is barred by law.

II. GROUNDS FOR DISMISSAL

A. {primary_ground}
{primary_argument}

B. {secondary_ground}
{secondary_argument}

III. RELIEF REQUESTED
Defendant respectfully requests that this Court:
1. Grant this Motion to Dismiss with prejudice;
2. Discharge the Defendant from custody;
3. Grant such other relief as the Court deems just and proper.

[SIGNATURE BLOCK]
        """
        
        return template.format(
            primary_ground=grounds,
            primary_argument="[Develop primary legal argument]",
            secondary_ground="[Alternative ground if applicable]",
            secondary_argument="[Develop alternative argument]"
        )
    
    def _draft_discovery_motion(self, discovery_type: str) -> str:
        """Draft discovery motions and requests."""
        template = """
MOTION TO COMPEL DISCOVERY

Defendant moves to compel the State to provide the following discovery:

I. BRADY MATERIAL
All exculpatory and impeachment evidence as required under Brady v. Maryland, 373 U.S. 83 (1963)

II. SPECIFIC REQUESTS
1. All police reports, witness statements, and investigative notes
2. All audio/video recordings related to this case
3. All forensic and scientific evidence and reports
4. Criminal histories of all State witnesses
5. All communications between law enforcement and witnesses
6. Any evidence of inducements, threats, or promises to witnesses

III. LEGAL BASIS
The requested materials are required under:
- Rule 3.220, Florida Rules of Criminal Procedure
- Brady v. Maryland and progeny
- The Sixth Amendment right to effective assistance of counsel
- The Due Process Clause of the Fourteenth Amendment

[SIGNATURE BLOCK]
        """
        
        return template
    
    def _draft_pretrial_motion(self, motion_type: str) -> str:
        """Draft various pretrial motions."""
        motions = {
            "speedy_trial": "DEMAND FOR SPEEDY TRIAL",
            "severance": "MOTION TO SEVER COUNTS/DEFENDANTS",
            "continuance": "MOTION FOR CONTINUANCE",
            "limine": "MOTION IN LIMINE",
            "bond": "MOTION FOR BOND REDUCTION"
        }
        
        return f"Drafting {motions.get(motion_type, 'PRETRIAL MOTION')}...\n[Template would be inserted here]"
    
    def _format_citations(self, citation: str) -> str:
        """Format citations in proper Bluebook format."""
        # Basic Bluebook formatting rules
        formatting_rules = """
        Bluebook Citation Format:
        - Cases: Party v. Party, Vol. Reporter Page (Court Year)
        - Statutes: Title U.S.C. § Section (Year)
        - Regulations: Title C.F.R. § Section (Year)
        - State Cases: Party v. Party, Vol. State Reporter Page (State Court Year)
        """
        
        return f"Formatted citation: {citation}\n{formatting_rules}"
    
    def create_drafting_task(self, motion_type: str, case_facts: Dict[str, Any], legal_research: str) -> Task:
        """Create a motion drafting task."""
        task_description = f"""
        Draft a professional {motion_type} for criminal defense case.
        
        Case Information:
        - Client: {case_facts.get('client_name', 'Defendant')}
        - Charges: {case_facts.get('charges', 'As specified')}
        - Court: {case_facts.get('court', 'Circuit Court')}
        - Case Number: {case_facts.get('case_number', '[CASE NUMBER]')}
        
        Key Facts:
        {case_facts.get('facts', 'To be provided')}
        
        Legal Research Provided:
        {legal_research}
        
        Requirements:
        1. Use proper legal formatting and structure
        2. Include all necessary sections (caption, introduction, facts, argument, conclusion)
        3. Cite all legal authorities in proper Bluebook format
        4. Use persuasive but professional tone
        5. Include certificate of service
        6. Ensure all arguments are legally sound and well-supported
        7. Address potential counterarguments
        8. Request specific relief
        
        The motion should be ready for attorney review and filing.
        """
        
        return Task(
            description=task_description,
            agent=self.agent,
            expected_output=f"Complete {motion_type} ready for filing"
        )