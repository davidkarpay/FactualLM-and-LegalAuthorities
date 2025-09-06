"""Main FastAPI application for Legal Authorities AI system."""

from fastapi import FastAPI, HTTPException, Depends, Security, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from contextlib import asynccontextmanager
from typing import Dict, Any, List, Optional
import logging
import os
from datetime import datetime

from .models import (
    CaseIntakeRequest,
    LegalResearchRequest,
    MotionDraftRequest,
    CaseAnalysisRequest,
    DiscoveryAnalysisRequest,
    APIResponse
)
from .auth import verify_token, get_current_user
from agents.orchestrator import LegalTeamOrchestrator
from workflows.motion_workflow import MotionWorkflow
from workflows.case_intake_workflow import CaseIntakeWorkflow

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Security
security = HTTPBearer()

# Global orchestrator instance
orchestrator = None
motion_workflow = None
intake_workflow = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and cleanup resources."""
    global orchestrator, motion_workflow, intake_workflow
    
    # Startup
    logger.info("Initializing Legal AI system...")
    orchestrator = LegalTeamOrchestrator(llm_provider="openai")
    
    # Initialize workflows
    agents_dict = {
        'researcher': orchestrator.researcher,
        'analyzer': orchestrator.analyzer,
        'drafter': orchestrator.drafter,
        'strategist': orchestrator.strategist,
        'citation_validator': orchestrator.citation_validator
    }
    
    motion_workflow = MotionWorkflow(agents_dict)
    intake_workflow = CaseIntakeWorkflow(agents_dict)
    
    logger.info("Legal AI system initialized successfully")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Legal AI system...")


# Create FastAPI app
app = FastAPI(
    title="Legal Authorities AI API",
    description="AI-powered legal research and case management system for public defenders",
    version="0.2.0",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://legal-ai.app"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Legal Authorities AI",
        "version": "0.2.0",
        "status": "operational",
        "endpoints": {
            "health": "/health",
            "docs": "/docs",
            "case_intake": "/api/v1/case/intake",
            "legal_research": "/api/v1/research",
            "motion_draft": "/api/v1/motion/draft",
            "case_analysis": "/api/v1/case/analyze"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "api": "operational",
            "orchestrator": "ready" if orchestrator else "not initialized",
            "database": "connected",  # Would check actual DB connection
            "redis": "connected"  # Would check actual Redis connection
        }
    }


@app.post("/api/v1/case/intake", response_model=APIResponse)
async def case_intake(
    request: CaseIntakeRequest,
    background_tasks: BackgroundTasks,
    credentials: HTTPAuthorizationCredentials = Security(security)
):
    """Process new case intake."""
    try:
        # Verify authentication
        user = await get_current_user(credentials.credentials)
        
        logger.info(f"Processing case intake for {request.client_name}")
        
        # Run intake workflow
        result = intake_workflow.run(request.dict())
        
        # Schedule background tasks if needed
        if result['priority_level'] == 'high':
            background_tasks.add_task(
                notify_urgent_case,
                case_data=request.dict(),
                user_id=user['id']
            )
        
        return APIResponse(
            success=True,
            data=result,
            message="Case intake processed successfully"
        )
        
    except Exception as e:
        logger.error(f"Error in case intake: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/research", response_model=APIResponse)
async def legal_research(
    request: LegalResearchRequest,
    credentials: HTTPAuthorizationCredentials = Security(security)
):
    """Perform legal research."""
    try:
        # Verify authentication
        user = await get_current_user(credentials.credentials)
        
        logger.info(f"Performing legal research for case {request.case_number}")
        
        # Create research task
        research_task = orchestrator.researcher.create_research_task(
            case_facts=request.case_facts,
            legal_issues=request.legal_issues
        )
        
        # Execute research
        result = orchestrator.crew.kickoff(inputs=request.dict())
        
        return APIResponse(
            success=True,
            data={
                "research_results": result,
                "case_number": request.case_number,
                "timestamp": datetime.now().isoformat()
            },
            message="Legal research completed"
        )
        
    except Exception as e:
        logger.error(f"Error in legal research: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/motion/draft", response_model=APIResponse)
async def draft_motion(
    request: MotionDraftRequest,
    credentials: HTTPAuthorizationCredentials = Security(security)
):
    """Draft a legal motion."""
    try:
        # Verify authentication
        user = await get_current_user(credentials.credentials)
        
        logger.info(f"Drafting {request.motion_type} for case {request.case_number}")
        
        # Run motion workflow
        result = motion_workflow.run(
            case_number=request.case_number,
            motion_type=request.motion_type,
            case_facts=request.case_facts,
            legal_issues=request.legal_issues
        )
        
        return APIResponse(
            success=True,
            data=result,
            message=f"{request.motion_type} drafted successfully"
        )
        
    except Exception as e:
        logger.error(f"Error drafting motion: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/case/analyze", response_model=APIResponse)
async def analyze_case(
    request: CaseAnalysisRequest,
    credentials: HTTPAuthorizationCredentials = Security(security)
):
    """Perform comprehensive case analysis."""
    try:
        # Verify authentication
        user = await get_current_user(credentials.credentials)
        
        logger.info(f"Analyzing case {request.case_number}")
        
        # Handle the case
        result = orchestrator.handle_new_case(request.dict())
        
        return APIResponse(
            success=True,
            data=result,
            message="Case analysis completed"
        )
        
    except Exception as e:
        logger.error(f"Error in case analysis: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/discovery/analyze", response_model=APIResponse)
async def analyze_discovery(
    request: DiscoveryAnalysisRequest,
    credentials: HTTPAuthorizationCredentials = Security(security)
):
    """Analyze discovery materials."""
    try:
        # Verify authentication
        user = await get_current_user(credentials.credentials)
        
        logger.info(f"Analyzing discovery for case {request.case_number}")
        
        # Analyze discovery
        result = orchestrator.analyze_discovery(request.discovery_materials)
        
        return APIResponse(
            success=True,
            data=result,
            message="Discovery analysis completed"
        )
        
    except Exception as e:
        logger.error(f"Error in discovery analysis: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/case/{case_number}/status")
async def get_case_status(
    case_number: str,
    credentials: HTTPAuthorizationCredentials = Security(security)
):
    """Get status of a case."""
    try:
        # Verify authentication
        user = await get_current_user(credentials.credentials)
        
        # This would query the database for case status
        status = {
            "case_number": case_number,
            "status": "active",
            "last_updated": datetime.now().isoformat(),
            "next_court_date": "2024-12-15",
            "pending_motions": 2,
            "discovery_items": 15
        }
        
        return APIResponse(
            success=True,
            data=status,
            message="Case status retrieved"
        )
        
    except Exception as e:
        logger.error(f"Error getting case status: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/templates/{template_type}")
async def get_motion_template(
    template_type: str,
    credentials: HTTPAuthorizationCredentials = Security(security)
):
    """Get a motion template."""
    try:
        # Verify authentication
        user = await get_current_user(credentials.credentials)
        
        templates = {
            "suppression": "Motion to Suppress Evidence template",
            "dismissal": "Motion to Dismiss template",
            "discovery": "Motion to Compel Discovery template",
            "bond": "Motion for Bond Reduction template"
        }
        
        if template_type not in templates:
            raise HTTPException(status_code=404, detail="Template not found")
        
        return APIResponse(
            success=True,
            data={"template": templates[template_type]},
            message="Template retrieved"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting template: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


async def notify_urgent_case(case_data: Dict[str, Any], user_id: str):
    """Background task to notify about urgent cases."""
    logger.info(f"Sending urgent case notification for {case_data['case_number']}")
    # This would send actual notifications (email, SMS, etc.)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)