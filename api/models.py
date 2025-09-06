"""Pydantic models for API requests and responses."""

from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class MotionType(str, Enum):
    """Types of legal motions."""
    SUPPRESSION = "suppression"
    DISMISSAL = "dismissal"
    DISCOVERY = "discovery"
    BOND = "bond"
    SPEEDY_TRIAL = "speedy_trial"
    SEVERANCE = "severance"
    LIMINE = "limine"
    CONTINUANCE = "continuance"


class PriorityLevel(str, Enum):
    """Case priority levels."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class CaseIntakeRequest(BaseModel):
    """Request model for case intake."""
    client_name: str = Field(..., description="Client's full name")
    client_contact: Optional[str] = Field(None, description="Client contact information")
    case_number: Optional[str] = Field(None, description="Case number if assigned")
    charges: List[str] = Field(..., description="List of charges")
    arrest_date: Optional[str] = Field(None, description="Date of arrest")
    next_court_date: Optional[str] = Field(None, description="Next scheduled court date")
    facts_summary: str = Field(..., description="Summary of case facts")
    evidence_list: List[str] = Field(default_factory=list, description="List of evidence")
    witness_list: List[str] = Field(default_factory=list, description="List of witnesses")
    in_custody: bool = Field(False, description="Whether client is in custody")
    
    @validator('charges')
    def validate_charges(cls, v):
        if not v or len(v) == 0:
            raise ValueError("At least one charge must be specified")
        return v
    
    class Config:
        schema_extra = {
            "example": {
                "client_name": "John Doe",
                "client_contact": "555-0123",
                "charges": ["Possession of Controlled Substance", "Resisting Arrest"],
                "arrest_date": "2024-01-15",
                "next_court_date": "2024-02-01",
                "facts_summary": "Client was stopped for traffic violation. Officer claimed to smell marijuana.",
                "evidence_list": ["Body camera footage", "Field test results"],
                "witness_list": ["Officer Smith", "Passenger Jane Doe"],
                "in_custody": False
            }
        }


class LegalResearchRequest(BaseModel):
    """Request model for legal research."""
    case_number: str = Field(..., description="Case number")
    case_facts: str = Field(..., description="Relevant case facts")
    legal_issues: List[str] = Field(..., description="Legal issues to research")
    jurisdiction: Optional[str] = Field("Federal", description="Jurisdiction")
    include_precedents: bool = Field(True, description="Include case precedents")
    include_statutes: bool = Field(True, description="Include relevant statutes")
    
    class Config:
        schema_extra = {
            "example": {
                "case_number": "2024-CR-001234",
                "case_facts": "Warrantless search of vehicle during traffic stop",
                "legal_issues": ["Fourth Amendment", "Probable Cause", "Search Incident to Arrest"],
                "jurisdiction": "Federal",
                "include_precedents": True,
                "include_statutes": True
            }
        }


class MotionDraftRequest(BaseModel):
    """Request model for motion drafting."""
    case_number: str = Field(..., description="Case number")
    motion_type: MotionType = Field(..., description="Type of motion to draft")
    case_facts: str = Field(..., description="Relevant case facts")
    legal_issues: List[str] = Field(..., description="Legal issues to address")
    supporting_evidence: Optional[List[str]] = Field(None, description="Supporting evidence")
    relief_sought: str = Field(..., description="Specific relief requested")
    
    class Config:
        schema_extra = {
            "example": {
                "case_number": "2024-CR-001234",
                "motion_type": "suppression",
                "case_facts": "Evidence obtained through warrantless search",
                "legal_issues": ["Fourth Amendment violation", "Lack of probable cause"],
                "supporting_evidence": ["Body camera footage", "Officer testimony"],
                "relief_sought": "Suppress all evidence obtained from illegal search"
            }
        }


class CaseAnalysisRequest(BaseModel):
    """Request model for case analysis."""
    case_number: str = Field(..., description="Case number")
    client_name: str = Field(..., description="Client name")
    charges: List[str] = Field(..., description="List of charges")
    facts: str = Field(..., description="Detailed case facts")
    evidence: Optional[str] = Field(None, description="Available evidence")
    issues: Optional[List[str]] = Field(None, description="Identified legal issues")
    
    class Config:
        schema_extra = {
            "example": {
                "case_number": "2024-CR-001234",
                "client_name": "John Doe",
                "charges": ["Drug Possession", "Intent to Distribute"],
                "facts": "Client arrested after controlled buy operation",
                "evidence": "Recorded conversations, marked bills, substance testing",
                "issues": ["Entrapment", "Chain of custody", "Miranda violations"]
            }
        }


class DiscoveryMaterial(BaseModel):
    """Model for discovery material."""
    type: str = Field(..., description="Type of discovery material")
    description: str = Field(..., description="Description of material")
    content: Optional[str] = Field(None, description="Content if available")
    date_received: Optional[str] = Field(None, description="Date received")
    
    class Config:
        schema_extra = {
            "example": {
                "type": "witness_statement",
                "description": "Statement from Officer Smith",
                "content": "Observed defendant at scene",
                "date_received": "2024-01-20"
            }
        }


class DiscoveryAnalysisRequest(BaseModel):
    """Request model for discovery analysis."""
    case_number: str = Field(..., description="Case number")
    discovery_materials: List[DiscoveryMaterial] = Field(..., description="Discovery materials to analyze")
    focus_areas: Optional[List[str]] = Field(None, description="Specific areas to focus on")
    
    class Config:
        schema_extra = {
            "example": {
                "case_number": "2024-CR-001234",
                "discovery_materials": [
                    {
                        "type": "witness_statement",
                        "description": "Officer testimony",
                        "content": "Observed suspicious behavior"
                    },
                    {
                        "type": "evidence",
                        "description": "Lab report",
                        "content": "Substance tested positive"
                    }
                ],
                "focus_areas": ["Witness credibility", "Chain of custody"]
            }
        }


class APIResponse(BaseModel):
    """Standard API response model."""
    success: bool = Field(..., description="Whether the request was successful")
    data: Optional[Dict[str, Any]] = Field(None, description="Response data")
    message: str = Field(..., description="Response message")
    errors: Optional[List[str]] = Field(None, description="List of errors if any")
    timestamp: datetime = Field(default_factory=datetime.now, description="Response timestamp")
    
    class Config:
        schema_extra = {
            "example": {
                "success": True,
                "data": {"result": "Operation completed"},
                "message": "Request processed successfully",
                "errors": None,
                "timestamp": "2024-01-15T10:30:00"
            }
        }


class UserCredentials(BaseModel):
    """User authentication credentials."""
    username: str = Field(..., description="Username")
    password: str = Field(..., description="Password")
    
    class Config:
        schema_extra = {
            "example": {
                "username": "attorney@legalai.com",
                "password": "SecurePassword123!"
            }
        }


class TokenResponse(BaseModel):
    """JWT token response."""
    access_token: str = Field(..., description="JWT access token")
    token_type: str = Field(default="bearer", description="Token type")
    expires_in: int = Field(..., description="Token expiration time in seconds")
    
    class Config:
        schema_extra = {
            "example": {
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "token_type": "bearer",
                "expires_in": 3600
            }
        }