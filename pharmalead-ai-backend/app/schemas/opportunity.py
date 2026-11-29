from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.opportunity import OpportunityStage


class OpportunityCreateRequest(BaseModel):
    lead_id: int
    assigned_rep_id: Optional[int] = None
    title: str = Field(min_length=3, max_length=255)
    stage: OpportunityStage = OpportunityStage.DISCOVERY
    estimated_value: float = Field(default=0.0, ge=0.0)
    expected_close_date: Optional[datetime] = None


class OpportunityUpdateRequest(BaseModel):
    stage: Optional[OpportunityStage] = None
    estimated_value: Optional[float] = Field(default=None, ge=0.0)
    meeting_outcome: Optional[str] = None
    lost_reason: Optional[str] = None
    expected_close_date: Optional[datetime] = None


class OpportunityResponse(BaseModel):
    id: int
    lead_id: int
    assigned_rep_id: Optional[int]
    title: str
    stage: OpportunityStage
    estimated_value: float
    conversion_probability: float
    prediction_method: str
    risk_classification: str
    is_stalled: bool
    meeting_outcome: Optional[str]
    lost_reason: Optional[str]
    expected_close_date: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OpportunityPredictionOut(BaseModel):
    opportunity_id: int
    conversion_probability: float
    prediction_method: str
    risk_classification: str
    is_stalled: bool
    pipeline_weighted_value: float
    follow_up_priority: str
    recommended_next_actions: List[str]
    risk_factors: List[str]
