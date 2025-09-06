"""Legal Researcher Agent - Specialized in case law and statute research."""

from crewai import Agent, Task
from langchain.tools import Tool
from langchain_community.tools import DuckDuckGoSearchRun
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)


class LegalResearcherAgent:
    """Agent specialized in legal research, case law analysis, and statute interpretation."""
    
    def __init__(self, llm, vector_store=None):
        self.llm = llm
        self.vector_store = vector_store
        self.search_tool = DuckDuckGoSearchRun()
        
        # Initialize the agent
        self.agent = Agent(
            role='Senior Legal Researcher',
            goal='Find relevant case law, statutes, and legal precedents to support defense strategies',
            backstory="""You are an experienced legal researcher with 20+ years of experience 
            in criminal defense. You specialize in finding obscure but powerful precedents, 
            identifying constitutional issues, and building comprehensive legal research memos. 
            You have access to federal and state case law databases, statutes, and regulations.""",
            verbose=True,
            allow_delegation=False,
            tools=self._create_tools(),
            llm=llm
        )
    
    def _create_tools(self) -> List[Tool]:
        """Create specialized tools for legal research."""
        tools = []
        
        # Case law search tool
        tools.append(Tool(
            name="search_case_law",
            description="Search for relevant case law and legal precedents",
            func=self._search_case_law
        ))
        
        # Statute search tool
        tools.append(Tool(
            name="search_statutes",
            description="Search federal and state statutes",
            func=self._search_statutes
        ))
        
        # Constitutional analysis tool
        tools.append(Tool(
            name="analyze_constitutional_issues",
            description="Identify potential constitutional violations or defenses",
            func=self._analyze_constitutional_issues
        ))
        
        # Citation validator
        tools.append(Tool(
            name="validate_citations",
            description="Validate legal citations and ensure proper Bluebook format",
            func=self._validate_citations
        ))
        
        if self.vector_store:
            tools.append(Tool(
                name="search_local_database",
                description="Search internal database of cases and documents",
                func=self._search_vector_store
            ))
        
        return tools
    
    def _search_case_law(self, query: str) -> str:
        """Search for relevant case law."""
        try:
            # Add legal search modifiers
            legal_query = f"case law legal precedent {query}"
            results = self.search_tool.run(legal_query)
            return f"Case law search results for '{query}':\n{results}"
        except Exception as e:
            logger.error(f"Error searching case law: {e}")
            return f"Error searching case law: {str(e)}"
    
    def _search_statutes(self, query: str) -> str:
        """Search for relevant statutes."""
        try:
            statute_query = f"statute USC CFR {query}"
            results = self.search_tool.run(statute_query)
            return f"Statute search results for '{query}':\n{results}"
        except Exception as e:
            logger.error(f"Error searching statutes: {e}")
            return f"Error searching statutes: {str(e)}"
    
    def _analyze_constitutional_issues(self, facts: str) -> str:
        """Analyze potential constitutional issues in a case."""
        constitutional_amendments = [
            "Fourth Amendment (search and seizure)",
            "Fifth Amendment (self-incrimination, due process)",
            "Sixth Amendment (right to counsel, speedy trial)",
            "Eighth Amendment (cruel and unusual punishment)",
            "Fourteenth Amendment (equal protection, due process)"
        ]
        
        analysis = "Constitutional Analysis:\n"
        for amendment in constitutional_amendments:
            analysis += f"\n{amendment}:\n"
            query = f"{amendment} violation {facts}"
            try:
                result = self.search_tool.run(query)
                analysis += f"  {result[:200]}...\n"
            except:
                analysis += "  Analysis pending...\n"
        
        return analysis
    
    def _validate_citations(self, citation: str) -> str:
        """Validate and format legal citations."""
        # Basic validation logic
        if "v." in citation or "U.S." in citation or "F." in citation:
            return f"Citation '{citation}' appears valid. Ensure proper Bluebook format."
        else:
            return f"Citation '{citation}' may need formatting. Check Bluebook rules."
    
    def _search_vector_store(self, query: str) -> str:
        """Search the local vector database."""
        if not self.vector_store:
            return "Vector store not configured"
        
        try:
            results = self.vector_store.similarity_search(query, k=5)
            formatted_results = "\n".join([f"- {doc.page_content[:200]}..." for doc in results])
            return f"Local database results:\n{formatted_results}"
        except Exception as e:
            logger.error(f"Error searching vector store: {e}")
            return f"Error searching vector store: {str(e)}"
    
    def create_research_task(self, case_facts: str, legal_issues: List[str]) -> Task:
        """Create a comprehensive legal research task."""
        task_description = f"""
        Conduct comprehensive legal research for a criminal defense case.
        
        Case Facts:
        {case_facts}
        
        Legal Issues to Research:
        {', '.join(legal_issues)}
        
        Your research should include:
        1. Relevant case law precedents (binding and persuasive)
        2. Applicable statutes and regulations
        3. Constitutional issues and potential violations
        4. Procedural defenses
        5. Substantive defenses
        6. Similar cases with favorable outcomes
        
        Provide citations in proper Bluebook format and organize findings by issue.
        """
        
        return Task(
            description=task_description,
            agent=self.agent,
            expected_output="Comprehensive legal research memo with citations"
        )