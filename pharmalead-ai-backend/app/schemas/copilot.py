from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class CopilotChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=4000)
    lead_id: Optional[int] = None
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)


class CopilotChatResponse(BaseModel):
    answer: str
    verified_facts: List[str]
    recommendations: List[str]
    missing_information: List[str]
    tools_invoked: List[str]
    requires_human_approval: bool = True
    token_usage: Dict[str, int] = Field(default_factory=dict)


class NotificationResponse(BaseModel):
    id: int
    recipient_user_id: int
    lead_id: Optional[int]
    notification_type: str
    severity: str
    title: str
    message: str
    is_read: bool
    read_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class AnalyticsOverviewResponse(BaseModel):
    total_leads: int
    qualified_leads: int
    unqualified_leads: int
    high_priority_leads: int
    pending_assignments: int
    average_assignment_hours: Optional[float]
    opportunities_created: int
    conversion_rate: float
    stalled_opportunities: int
    total_pipeline_value: float
    weighted_pipeline_value: float
    lead_source_effectiveness: List[Dict[str, Any]]
