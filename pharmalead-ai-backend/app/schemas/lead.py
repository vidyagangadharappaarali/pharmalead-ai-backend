from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field

from app.models.lead import LeadChannel, LeadStatus


class LeadCreateRequest(BaseModel):
    contact_name: str = Field(min_length=2, max_length=180)
    contact_role: Optional[str] = Field(default=None, max_length=120)
    contact_email: Optional[EmailStr] = None
    contact_phone: Optional[str] = Field(default=None, max_length=40)
    organization_name: str = Field(min_length=2, max_length=255)
    organization_type: str = Field(default="hospital", max_length=80)
    city: Optional[str] = Field(default=None, max_length=120)
    state: Optional[str] = Field(default=None, max_length=120)
    country: str = Field(default="India", max_length=80)
    specialty: Optional[str] = Field(default=None, max_length=120)
    therapeutic_area: Optional[str] = Field(default=None, max_length=120)
    product_interest: Optional[str] = Field(default=None, max_length=255)
    purchase_intent: str = Field(default="medium", max_length=40)
    estimated_annual_value: float = Field(default=0.0, ge=0.0)
    engagement_count: int = Field(default=1, ge=0)
    channel: LeadChannel = LeadChannel.MANUAL
    source_name: str = Field(default="Direct Registration", max_length=120)
    raw_inquiry_text: Optional[str] = None
    promotional_consent: bool = False


class LeadUpdateRequest(BaseModel):
    contact_name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    contact_role: Optional[str] = None
    contact_email: Optional[EmailStr] = None
    contact_phone: Optional[str] = None
    organization_name: Optional[str] = None
    organization_type: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    specialty: Optional[str] = None
    therapeutic_area: Optional[str] = None
    product_interest: Optional[str] = None
    purchase_intent: Optional[str] = None
    estimated_annual_value: Optional[float] = Field(default=None, ge=0.0)
    engagement_count: Optional[int] = Field(default=None, ge=0)
    status: Optional[LeadStatus] = None
    raw_inquiry_text: Optional[str] = None


class LeadInteractionCreate(BaseModel):
    interaction_type: str = Field(max_length=60)
    channel: str = Field(max_length=60)
    summary: str = Field(min_length=3)
    outcome: Optional[str] = None


class DuplicateCandidate(BaseModel):
    candidate_lead_id: int
    organization_name: str
    contact_name: str
    contact_email: Optional[str] = None
    similarity_score: float
    match_reasons: List[str]


class LeadResponse(BaseModel):
    id: int
    contact_name: str
    contact_role: Optional[str]
    contact_email: Optional[str]
    contact_phone: Optional[str]
    organization_name: str
    organization_type: str
    city: Optional[str]
    state: Optional[str]
    country: str
    specialty: Optional[str]
    therapeutic_area: Optional[str]
    product_interest: Optional[str]
    purchase_intent: str
    estimated_annual_value: float
    engagement_count: int
    status: LeadStatus
    enrichment_confidence: float
    data_completeness: float
    enrichment_metadata: Dict[str, Any]
    is_duplicate_flagged: bool
    duplicate_of_lead_id: Optional[int]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LeadCreateResult(BaseModel):
    lead: LeadResponse
    potential_duplicates: List[DuplicateCandidate] = []


class CSVImportResult(BaseModel):
    imported_count: int
    duplicate_flagged_count: int
    rejected_count: int
    errors: List[str]
    lead_ids: List[int]
