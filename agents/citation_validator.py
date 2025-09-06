"""Citation Validator Agent - Specialized in validating and formatting legal citations."""

from crewai import Agent, Task
from langchain.tools import Tool
from typing import List, Dict, Any
import re
import logging

logger = logging.getLogger(__name__)


class CitationValidatorAgent:
    """Agent specialized in validating and formatting legal citations to Bluebook standards."""
    
    def __init__(self, llm):
        self.llm = llm
        
        self.agent = Agent(
            role='Legal Citation Expert',
            goal='Ensure all legal citations are accurate, properly formatted, and comply with Bluebook standards',
            backstory="""You are a meticulous legal citation expert with encyclopedic knowledge 
            of the Bluebook citation format. You've edited law review articles, judicial opinions, 
            and appellate briefs. You can spot citation errors instantly and know the precise 
            formatting rules for every type of legal authority. Your attention to detail ensures 
            that every document meets the highest standards of legal writing.""",
            verbose=True,
            allow_delegation=False,
            tools=self._create_tools(),
            llm=llm
        )
    
    def _create_tools(self) -> List[Tool]:
        """Create specialized tools for citation validation."""
        tools = []
        
        tools.append(Tool(
            name="validate_case_citation",
            description="Validate and format case citations",
            func=self._validate_case_citation
        ))
        
        tools.append(Tool(
            name="validate_statute_citation",
            description="Validate and format statute citations",
            func=self._validate_statute_citation
        ))
        
        tools.append(Tool(
            name="validate_regulation_citation",
            description="Validate and format regulation citations",
            func=self._validate_regulation_citation
        ))
        
        tools.append(Tool(
            name="check_pin_cites",
            description="Verify pin citations and page references",
            func=self._check_pin_cites
        ))
        
        tools.append(Tool(
            name="format_signals",
            description="Format citation signals properly",
            func=self._format_signals
        ))
        
        return tools
    
    def _validate_case_citation(self, citation: str) -> str:
        """Validate and format case citations."""
        # Pattern for federal case citations
        federal_pattern = r'(\w+)\s+v\.\s+(\w+),\s+(\d+)\s+(U\.S\.|F\.\d?d|F\. Supp\.\d?d)\s+(\d+)(?:\s+\(([^)]+)\))?'
        
        # Pattern for state case citations
        state_pattern = r'(\w+)\s+v\.\s+(\w+),\s+(\d+)\s+([A-Z][a-z]+\.?\s?\d?d?)\s+(\d+)(?:\s+\(([^)]+)\))?'
        
        corrections = []
        
        # Check formatting
        if not re.search(federal_pattern, citation) and not re.search(state_pattern, citation):
            corrections.append("Citation format appears incorrect")
        
        # Check for common errors
        if "versus" in citation.lower():
            corrections.append("Use 'v.' not 'versus'")
        
        if not re.search(r'\d{4}\)', citation):
            corrections.append("Missing year in parenthetical")
        
        if corrections:
            return f"Citation issues found:\n" + "\n".join(corrections)
        else:
            return f"Citation appears valid: {citation}"
    
    def _validate_statute_citation(self, citation: str) -> str:
        """Validate and format statute citations."""
        # Pattern for U.S.C. citations
        usc_pattern = r'(\d+)\s+U\.S\.C\.\s+§\s+(\d+)(?:\([a-z]\))?(?:\s+\(\d{4}\))?'
        
        # Pattern for state statute citations
        state_statute_pattern = r'([A-Z][a-z]+\.?\s+(?:Stat\.|Code|Rev\.\s+Stat\.))\s+(?:§|tit\.)\s+(\d+)'
        
        corrections = []
        
        if "USC" in citation and "U.S.C." not in citation:
            corrections.append("Use 'U.S.C.' with periods")
        
        if "Section" in citation:
            corrections.append("Use '§' symbol instead of 'Section'")
        
        if not re.search(r'§\s+\d+', citation):
            corrections.append("Section number should follow § symbol")
        
        if corrections:
            return f"Statute citation issues:\n" + "\n".join(corrections)
        else:
            return f"Statute citation appears valid: {citation}"
    
    def _validate_regulation_citation(self, citation: str) -> str:
        """Validate and format regulation citations."""
        # Pattern for C.F.R. citations
        cfr_pattern = r'(\d+)\s+C\.F\.R\.\s+§\s+(\d+\.?\d*)(?:\s+\(\d{4}\))?'
        
        corrections = []
        
        if "CFR" in citation and "C.F.R." not in citation:
            corrections.append("Use 'C.F.R.' with periods")
        
        if not re.search(cfr_pattern, citation):
            corrections.append("Format should be: Title C.F.R. § Section (Year)")
        
        if corrections:
            return f"Regulation citation issues:\n" + "\n".join(corrections)
        else:
            return f"Regulation citation appears valid: {citation}"
    
    def _check_pin_cites(self, citation: str) -> str:
        """Verify pin citations and page references."""
        # Check for pin cites
        pin_cite_pattern = r'\d+,\s+\d+'  # Main page, pin cite
        
        if ", at " in citation:
            return "Use comma and page number directly, not ', at'"
        
        if re.search(pin_cite_pattern, citation):
            return f"Pin cite found and appears correct: {citation}"
        else:
            return "Consider adding pin cite for specific proposition"
    
    def _format_signals(self, text: str) -> str:
        """Format citation signals properly."""
        signals = {
            "see": "See",
            "see also": "See also",
            "see generally": "See generally",
            "cf.": "Cf.",
            "compare": "Compare",
            "but see": "But see",
            "see, e.g.,": "See, e.g.,",
            "accord": "Accord",
            "contra": "Contra"
        }
        
        formatted = text
        for wrong, correct in signals.items():
            # Check if signal is at start of citation sentence
            if text.lower().startswith(wrong):
                formatted = correct + text[len(wrong):]
        
        return f"Properly formatted signals: {formatted}"
    
    def create_validation_task(self, document: str) -> Task:
        """Create a citation validation task."""
        task_description = f"""
        Review and validate all legal citations in the following document.
        
        Document to Review:
        {document}
        
        Validation Requirements:
        1. Check all case citations for proper format
        2. Verify statute citations comply with Bluebook
        3. Validate regulation citations
        4. Ensure proper use of citation signals
        5. Verify pin cites for specific propositions
        6. Check short form citations are used correctly
        7. Ensure proper order of authorities
        8. Validate parenthetical information
        9. Check for citation sentences vs. clauses
        10. Verify footnote formatting (if applicable)
        
        Provide:
        - List of all citations found
        - Any formatting errors or corrections needed
        - Suggested corrections in proper Bluebook format
        - Overall citation compliance score (1-10)
        """
        
        return Task(
            description=task_description,
            agent=self.agent,
            expected_output="Complete citation validation report with corrections"
        )