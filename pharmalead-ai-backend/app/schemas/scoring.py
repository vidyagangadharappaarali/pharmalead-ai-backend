from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ScoringFactorOut(BaseModel):
    factor_name: str
    source_layer: str
    raw_value: str
    weight: float
    contribution_points: float
    evidence: str

    model_config = {"from_attributes": True}


class LeadScoreResponse(BaseModel):
    id: int
    lead_id: int
    rule_score: float
    ml_probability: Optional[float]
    final_score: float
    priority_category: str
    qualification_status: str
    scoring_method: str
    model_version: Optional[str]
    confidence_score: float
    data_completeness: float
    recommended_next_action: str
    explanation_summary: str
    factors: List[ScoringFactorOut]
    created_at: datetime

    model_config = {"from_attributes": True}


class ScoringConfigUpdate(BaseModel):
    weights: Dict[str, float]
    priority_thresholds: Dict[str, float]


class EnrichmentResponse(BaseModel):
    lead_id: int
    extracted_fields: Dict[str, Any]
    missing_fields: List[str]
    confidence: float
    method: str
    notes: str
