from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.assignment import AssignmentStatus


class RepExpertiseIn(BaseModel):
    therapeutic_area: str
    product_line: str
    customer_segment: str
    proficiency_score: float = Field(default=0.85, ge=0.0, le=1.0)
    years_experience: int = Field(default=2, ge=0)


class RepCreateRequest(BaseModel):
    user_id: int
    territory_id: Optional[int] = None
    employee_code: str = Field(max_length=40)
    phone: Optional[str] = None
    is_available: bool = True
    max_active_leads: int = Field(default=20, ge=1, le=200)
    historical_conversion_rate: float = Field(default=0.25, ge=0.0, le=1.0)
    expertise_areas: List[RepExpertiseIn] = []


class RepUpdateRequest(BaseModel):
    territory_id: Optional[int] = None
    phone: Optional[str] = None
    is_available: Optional[bool] = None
    max_active_leads: Optional[int] = Field(default=None, ge=1, le=200)
    historical_conversion_rate: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class RepResponse(BaseModel):
    id: int
    user_id: int
    full_name: Optional[str] = None
    territory_id: Optional[int]
    territory_name: Optional[str] = None
    employee_code: str
    is_available: bool
    max_active_leads: int
    current_active_leads: int
    historical_conversion_rate: float
    expertise_areas: List[RepExpertiseIn] = []

    model_config = {"from_attributes": True}


class AssignmentCandidate(BaseModel):
    representative_id: int
    rep_name: str
    employee_code: str
    territory: Optional[str]
    match_score: float
    score_breakdown: Dict[str, float]
    explanation: str
    current_active_leads: int
    max_active_leads: int


class AssignmentRecommendResponse(BaseModel):
    lead_id: int
    recommended_candidate: Optional[AssignmentCandidate]
    ranked_candidates: List[AssignmentCandidate]
    eligibility_notes: List[str]


class AssignmentApproveRequest(BaseModel):
    representative_id: int
    manager_approved: bool = True
    notes: Optional[str] = None


class AssignmentResponse(BaseModel):
    id: int
    lead_id: int
    representative_id: int
    approved_by_user_id: Optional[int]
    status: AssignmentStatus
    match_score: float
    score_breakdown: Dict[str, Any]
    explanation: str
    assigned_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}
