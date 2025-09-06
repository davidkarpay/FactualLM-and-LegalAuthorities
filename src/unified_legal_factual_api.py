#!/usr/bin/env python3
"""
Unified Legal-Factual API Gateway

This module provides a comprehensive REST API that integrates:
- Legal Authorities database (statutes, cases, precedents)
- FactualLM case management (facts, evidence, witnesses)
- Cross-system search and analysis
- Intelligent case building and gap analysis

Key endpoints:
- /api/v1/cases - Case management (CRUD)
- /api/v1/search - Unified legal and factual search
- /api/v1/analysis - Legal-factual correlation analysis
- /api/v1/investigation - Investigation planning and tracking
- /api/v1/recommendations - Intelligent case recommendations
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import asdict

from fastapi import FastAPI, HTTPException, BackgroundTasks, Query, Body, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from contextlib import asynccontextmanager

# Import our integrated components
from unified_case_manager import UnifiedCaseManager, UnifiedCase, CaseType
from cross_system_search import CrossSystemSearchEngine, CrossSystemSearchResult
from legal_to_factual_pipeline import LegalToFactualPipeline, InvestigationPlan
from unified_legal_search import ComprehensiveLegalSearchEngine

logger = logging.getLogger(__name__)

# Global instances
case_manager = None
search_engine = None
investigation_pipeline = None
legal_search = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and cleanup application resources."""
    global case_manager, search_engine, investigation_pipeline, legal_search
    
    # Startup
    logger.info("Initializing Unified Legal-Factual API...")
    
    data_dir = Path("data")
    cases_dir = Path("cases") 
    
    case_manager = UnifiedCaseManager(data_dir)
    search_engine = CrossSystemSearchEngine(data_dir, cases_dir)
    investigation_pipeline = LegalToFactualPipeline(data_dir)
    legal_search = ComprehensiveLegalSearchEngine()
    
    logger.info("API initialization complete")
    
    yield
    
    # Cleanup
    logger.info("Shutting down API...")


# Pydantic models for API
class CaseCreateRequest(BaseModel):
    """Request model for creating a new case."""
    case_number: str = Field(..., description="Unique case number")
    case_name: str = Field(..., description="Full case name")
    client_name: str = Field(..., description="Client's name")
    case_type: str = Field(default="criminal", description="Type of case")
    charges: List[str] = Field(..., description="List of charges")
    facts_summary: str = Field(..., description="Summary of case facts")
    evidence_items: List[Dict[str, Any]] = Field(default_factory=list)
    witness_list: List[Dict[str, Any]] = Field(default_factory=list)
    jurisdiction: str = Field(default="Florida", description="Legal jurisdiction")
    court_system: str = Field(default="Circuit Court", description="Court system")
    court_county: str = Field(default="", description="County")


class SearchRequest(BaseModel):
    """Request model for unified search."""
    query: str = Field(..., description="Search query")
    case_number: Optional[str] = Field(None, description="Specific case to search")
    include_similar_cases: bool = Field(True, description="Include similar cases")
    max_results: int = Field(10, description="Maximum results to return")
    search_type: str = Field("unified", description="Search type: unified, legal_only, factual_only")


class ComplexQueryRequest(BaseModel):
    """Request model for complex legal-factual queries."""
    legal_issue: str = Field(..., description="Legal issue or question")
    fact_pattern: str = Field(..., description="Factual pattern or circumstances")
    jurisdiction: str = Field(default="Florida", description="Legal jurisdiction")


class InvestigationRequest(BaseModel):
    """Request model for investigation planning."""
    case_number: str = Field(..., description="Case number")
    priority_level: str = Field(default="high", description="Priority level")
    deadline_days: int = Field(default=90, description="Investigation deadline in days")


class FactUpdateRequest(BaseModel):
    """Request model for updating case facts."""
    case_number: str = Field(..., description="Case number") 
    facts: List[Dict[str, Any]] = Field(..., description="New facts to add")


class GapAnalysisRequest(BaseModel):
    """Request model for gap analysis."""
    case_number: str = Field(..., description="Case number")
    legal_theory: Optional[str] = Field(None, description="Specific legal theory to analyze")


# Initialize FastAPI app
app = FastAPI(
    title="Unified Legal-Factual API",
    description="Integrated API for legal research and factual investigation",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Unified Legal-Factual API",
        "version": "1.0.0",
        "description": "Integrated legal research and case management system",
        "status": "operational",
        "endpoints": {
            "cases": "/api/v1/cases",
            "search": "/api/v1/search", 
            "analysis": "/api/v1/analysis",
            "investigation": "/api/v1/investigation",
            "recommendations": "/api/v1/recommendations"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "case_manager": "ready" if case_manager else "not initialized",
            "search_engine": "ready" if search_engine else "not initialized",
            "investigation_pipeline": "ready" if investigation_pipeline else "not initialized"
        }
    }


# Case Management Endpoints
@app.post("/api/v1/cases")
async def create_case(request: CaseCreateRequest):
    """Create a new unified case."""
    try:
        logger.info(f"Creating new case: {request.case_number}")
        
        # Convert request to case data
        case_data = request.dict()
        
        # Create unified case
        unified_case = case_manager.create_unified_case(case_data)
        
        # Add facts to search engine
        facts = []
        facts.append({
            "type": "summary",
            "content": request.facts_summary,
            "metadata": {"source": "intake"}
        })
        
        for evidence in request.evidence_items:
            facts.append({
                "type": "evidence",
                "content": evidence.get("description", ""),
                "metadata": evidence
            })
        
        for witness in request.witness_list:
            facts.append({
                "type": "witness", 
                "content": f"Witness: {witness.get('name', '')} - {witness.get('role', '')}",
                "metadata": witness
            })
        
        search_engine.add_case_facts(
            request.case_number,
            request.case_name,
            request.charges,
            facts
        )
        
        return {
            "success": True,
            "case_number": unified_case.case_number,
            "case_strength": unified_case.case_strength,
            "investigation_priorities": len(unified_case.investigation_priorities),
            "legal_theories": len(unified_case.legal_theories),
            "message": "Case created successfully"
        }
        
    except Exception as e:
        logger.error(f"Error creating case: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/cases/{case_number}")
async def get_case(case_number: str):
    """Get case details."""
    try:
        unified_case = case_manager.load_case(case_number)
        
        if not unified_case:
            raise HTTPException(status_code=404, detail="Case not found")
        
        # Convert to JSON-serializable format
        case_dict = asdict(unified_case)
        case_dict["created_date"] = unified_case.created_date.isoformat()
        case_dict["last_updated"] = unified_case.last_updated.isoformat()
        case_dict["factuallm_path"] = str(unified_case.factuallm_path) if unified_case.factuallm_path else None
        
        return {
            "success": True,
            "case": case_dict
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting case: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/v1/cases/{case_number}/facts")
async def update_case_facts(case_number: str, request: FactUpdateRequest):
    """Update case with new facts."""
    try:
        # Update in case manager
        success = case_manager.update_case_facts(case_number, {"facts": request.facts})
        
        if not success:
            raise HTTPException(status_code=404, detail="Case not found")
        
        # Update in search engine
        case = case_manager.load_case(case_number)
        if case:
            search_facts = []
            for fact in request.facts:
                search_facts.append({
                    "type": fact.get("type", "general"),
                    "content": fact.get("content", ""),
                    "metadata": fact.get("metadata", {})
                })
            
            search_engine.add_case_facts(
                case_number,
                case.case_name,
                case.charges,
                search_facts
            )
        
        return {
            "success": True,
            "message": "Case facts updated successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating case facts: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Search Endpoints
@app.post("/api/v1/search")
async def unified_search(request: SearchRequest):
    """Perform unified search across legal and factual data."""
    try:
        logger.info(f"Unified search: '{request.query}'")
        
        if request.search_type == "legal_only":
            # Legal authorities only
            results = search_engine._search_legal_authorities(request.query, request.max_results)
            return {
                "success": True,
                "query": request.query,
                "search_type": "legal_only",
                "results": [asdict(r) for r in results]
            }
            
        elif request.search_type == "factual_only":
            # Case facts only
            results = search_engine._search_case_facts(request.query, request.case_number, request.max_results)
            return {
                "success": True,
                "query": request.query,
                "search_type": "factual_only", 
                "results": results
            }
        
        else:
            # Unified search
            results = search_engine.unified_search(
                request.query,
                request.case_number,
                request.include_similar_cases,
                request.max_results
            )
            
            # Convert to JSON-serializable format
            return {
                "success": True,
                "query": results.query,
                "legal_results": [asdict(r) for r in results.legal_results],
                "factual_results": results.factual_results,
                "correlations": results.correlations,
                "recommendations": results.recommendations,
                "confidence_score": results.confidence_score,
                "timestamp": results.search_timestamp.isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error in search: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/search/complex")
async def complex_search(request: ComplexQueryRequest):
    """Perform complex legal-factual query."""
    try:
        logger.info(f"Complex query: {request.legal_issue} + {request.fact_pattern}")
        
        results = search_engine.complex_legal_factual_query(
            request.legal_issue,
            request.fact_pattern,
            request.jurisdiction
        )
        
        return {
            "success": True,
            "results": results
        }
        
    except Exception as e:
        logger.error(f"Error in complex search: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Investigation Endpoints
@app.post("/api/v1/investigation/plan")
async def create_investigation_plan(request: InvestigationRequest):
    """Create investigation plan for a case."""
    try:
        logger.info(f"Creating investigation plan for case {request.case_number}")
        
        # Get case data
        case = case_manager.load_case(request.case_number)
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        
        # Create legal analysis (simplified)
        legal_analysis = {
            "charges": case.charges,
            "constitutional_issues": case.constitutional_issues,
            "authorities": [asdict(auth) for auth in case.relevant_authorities]
        }
        
        case_data = {
            "case_number": case.case_number,
            "charges": case.charges,
            "facts_summary": case.facts_summary,
            "witness_list": [w.get("name", "") for w in case.witness_list]
        }
        
        # Create investigation plan
        plan = investigation_pipeline.create_investigation_plan(legal_analysis, case_data)
        
        # Export checklist
        checklist_path = Path(f"cases/{request.case_number}/investigation_plan.json")
        checklist_path.parent.mkdir(parents=True, exist_ok=True)
        investigation_pipeline.export_investigation_checklist(plan, checklist_path)
        
        return {
            "success": True,
            "case_number": plan.case_number,
            "total_tasks": len(plan.critical_tasks + plan.high_priority_tasks + 
                            plan.medium_priority_tasks + plan.low_priority_tasks),
            "critical_tasks": len(plan.critical_tasks),
            "estimated_hours": plan.estimated_hours,
            "budget_estimate": plan.budget_estimate,
            "investigation_deadline": plan.investigation_deadline.isoformat(),
            "checklist_path": str(checklist_path)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating investigation plan: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/investigation/{case_number}/recommendations")
async def get_investigation_recommendations(case_number: str):
    """Get investigation recommendations for a case."""
    try:
        recommendations = case_manager.get_investigation_recommendations(case_number)
        
        if "error" in recommendations:
            raise HTTPException(status_code=404, detail=recommendations["error"])
        
        return {
            "success": True,
            "recommendations": recommendations
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting recommendations: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Analysis Endpoints
@app.post("/api/v1/analysis/gap")
async def analyze_gaps(request: GapAnalysisRequest):
    """Perform gap analysis for a case."""
    try:
        case = case_manager.load_case(request.case_number)
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        
        # Analyze gaps in legal and factual support
        legal_gaps = []
        factual_gaps = []
        
        for theory in case.legal_theories:
            for element in theory.elements:
                if element.fact_strength < 0.5:
                    factual_gaps.extend(element.investigation_needs)
                if not element.statute_reference:
                    legal_gaps.append(f"Missing authority for {element.name}")
        
        # Generate recommendations to fill gaps
        recommendations = []
        if factual_gaps:
            recommendations.append("Priority factual investigations needed")
        if legal_gaps:
            recommendations.append("Additional legal research required")
        
        return {
            "success": True,
            "case_number": request.case_number,
            "case_strength": case.case_strength,
            "legal_gaps": list(set(legal_gaps)),
            "factual_gaps": list(set(factual_gaps)),
            "recommendations": recommendations,
            "gap_analysis_summary": {
                "total_legal_gaps": len(set(legal_gaps)),
                "total_factual_gaps": len(set(factual_gaps)),
                "priority_level": "high" if (legal_gaps or factual_gaps) else "low"
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in gap analysis: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/analysis/correlations")
async def analyze_correlations(
    legal_query: str = Query(..., description="Legal issue to analyze"),
    factual_query: str = Query(..., description="Factual pattern to correlate"),
    case_number: Optional[str] = Query(None, description="Specific case")
):
    """Analyze correlations between legal issues and factual patterns."""
    try:
        # Perform unified search to get correlations
        search_request = SearchRequest(
            query=f"{legal_query} {factual_query}",
            case_number=case_number,
            include_similar_cases=True,
            max_results=15
        )
        
        search_results = search_engine.unified_search(
            search_request.query,
            search_request.case_number,
            search_request.include_similar_cases,
            search_request.max_results
        )
        
        return {
            "success": True,
            "legal_query": legal_query,
            "factual_query": factual_query,
            "correlations": search_results.correlations,
            "correlation_count": len(search_results.correlations),
            "confidence_score": search_results.confidence_score,
            "recommendations": search_results.recommendations
        }
        
    except Exception as e:
        logger.error(f"Error analyzing correlations: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Utility Endpoints
@app.get("/api/v1/stats")
async def get_system_stats():
    """Get system statistics."""
    try:
        # Count cases
        cases_dir = Path("cases")
        case_count = len(list(cases_dir.glob("*/unified_case.json"))) if cases_dir.exists() else 0
        
        return {
            "success": True,
            "statistics": {
                "total_cases": case_count,
                "legal_authorities": "24,745 statutes + opinions + rules",
                "system_status": "operational",
                "last_updated": datetime.now().isoformat()
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host="0.0.0.0", port=8000)