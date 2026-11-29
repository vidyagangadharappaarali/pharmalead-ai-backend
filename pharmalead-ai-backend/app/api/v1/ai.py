from typing import Any, Dict

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.ai.gemini.client import GeminiGateway
from app.ai.gemini.copilot import SalesCopilotService
from app.ai.gemini.prompts import SUMMARY_SYSTEM_PROMPT
from app.api.v1.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.models.lead import Lead
from app.models.scoring import LeadScore
from app.models.user import User
from app.repositories.audit_repo import record_audit_log
from app.schemas.copilot import CopilotChatRequest, CopilotChatResponse
from app.schemas.scoring import EnrichmentResponse, LeadScoreResponse
from app.security.consent import has_promotional_consent
from app.security.rbac import require_permission
from app.services.enrichment_service import enrich_lead_record
from app.services.scoring_service import score_lead

router = APIRouter(prefix="/ai", tags=["AI Intelligence & Gemini Copilot"])

SUMMARY_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "executive_summary": {"type": "STRING"},
        "meeting_brief": {"type": "STRING"},
        "verified_facts": {"type": "ARRAY", "items": {"type": "STRING"}},
        "missing_information": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["executive_summary", "meeting_brief", "verified_facts", "missing_information"],
}

NBA_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "recommended_action": {"type": "STRING"},
        "rationale": {"type": "STRING"},
        "follow_up_draft_subject": {"type": "STRING"},
        "follow_up_draft_body": {"type": "STRING"},
        "requires_human_approval": {"type": "BOOLEAN"},
        "promotional_consent_verified": {"type": "BOOLEAN"},
    },
    "required": [
        "recommended_action",
        "rationale",
        "follow_up_draft_subject",
        "follow_up_draft_body",
        "requires_human_approval",
        "promotional_consent_verified",
    ],
}


@router.post("/score/{lead_id}", response_model=LeadScoreResponse)
@limiter.limit("30/minute")
def ai_score_lead(
    lead_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeadScoreResponse:
    require_permission(current_user, "ai:run")
    score_row = score_lead(db, lead_id)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="lead_scored",
        resource_type="lead",
        resource_id=str(lead_id),
        ip_address=request.client.host if request.client else None,
        details={"final_score": score_row.final_score, "method": score_row.scoring_method},
    )
    db.commit()
    return LeadScoreResponse.model_validate(score_row)


@router.post("/enrich/{lead_id}", response_model=EnrichmentResponse)
@limiter.limit("20/minute")
def ai_enrich_lead(
    lead_id: int,
    request: Request,
    supplemental_text: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EnrichmentResponse:
    require_permission(current_user, "ai:run")
    res = enrich_lead_record(db, lead_id=lead_id, supplemental_text=supplemental_text)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="lead_enriched",
        resource_type="lead",
        resource_id=str(lead_id),
        ip_address=request.client.host if request.client else None,
        details={"method": res["method"], "confidence": res["confidence"]},
    )
    db.commit()
    return EnrichmentResponse(**res)


@router.post("/summary/{lead_id}")
@limiter.limit("20/minute")
def ai_lead_summary(
    lead_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_permission(current_user, "ai:run")
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise NotFoundError("Lead", lead_id)

    latest_score = (
        db.query(LeadScore)
        .filter(LeadScore.lead_id == lead.id)
        .order_by(LeadScore.created_at.desc())
        .first()
    )
    gateway = GeminiGateway()
    prompt = (
        f"Generate a pharmaceutical executive summary and customer meeting brief for Lead #{lead.id}:\n"
        f"Organization: {lead.organization_name} ({lead.organization_type})\n"
        f"Contact: {lead.contact_name} ({lead.contact_role or 'Role unspecified'})\n"
        f"Location: {lead.city or 'Unknown'}, {lead.state or ''}\n"
        f"Therapeutic Area: {lead.therapeutic_area or 'Unknown'}\n"
        f"Product Interest: {lead.product_interest or 'Unknown'}\n"
        f"Purchase Intent: {lead.purchase_intent}\n"
        f"Estimated Annual Value: {lead.estimated_annual_value}\n"
        f"Latest Score: {latest_score.final_score if latest_score else 'Not scored yet'}\n"
        f"Raw Inquiry: {lead.raw_inquiry_text or 'None'}"
    )
    data, usage = gateway.generate_structured_json(
        system_instruction=SUMMARY_SYSTEM_PROMPT,
        prompt=prompt,
        response_schema=SUMMARY_SCHEMA,
    )
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="ai_summary_generated",
        resource_type="lead",
        resource_id=str(lead_id),
        ip_address=request.client.host if request.client else None,
        details={"token_usage": usage},
    )
    db.commit()
    return {"lead_id": lead.id, **data, "token_usage": usage}


@router.post("/next-best-action/{lead_id}")
@limiter.limit("20/minute")
def ai_next_best_action(
    lead_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_permission(current_user, "ai:run")
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise NotFoundError("Lead", lead_id)

    consent_ok = has_promotional_consent(db, lead.id)
    gateway = GeminiGateway()
    prompt = (
        f"Recommend the next best commercial action and draft a compliant follow-up outreach for Lead #{lead.id}.\n"
        f"Organization: {lead.organization_name} ({lead.organization_type}), City: {lead.city}\n"
        f"Contact: {lead.contact_name}, Therapeutic Area: {lead.therapeutic_area}, Product: {lead.product_interest}\n"
        f"Status: {lead.status.value}, Purchase Intent: {lead.purchase_intent}\n"
        f"Promotional Consent On Record: {consent_ok}\n"
        f"Reminder: Draft requires authorized human review before sending."
    )
    data, usage = gateway.generate_structured_json(
        system_instruction=SUMMARY_SYSTEM_PROMPT,
        prompt=prompt,
        response_schema=NBA_SCHEMA,
    )
    data["requires_human_approval"] = True
    data["promotional_consent_verified"] = consent_ok
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="ai_next_best_action_generated",
        resource_type="lead",
        resource_id=str(lead_id),
        ip_address=request.client.host if request.client else None,
        details={"consent_verified": consent_ok, "token_usage": usage},
    )
    db.commit()
    return {"lead_id": lead.id, **data, "token_usage": usage}


@router.post("/copilot/chat", response_model=CopilotChatResponse)
@limiter.limit("20/minute")
def copilot_chat(
    payload: CopilotChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CopilotChatResponse:
    require_permission(current_user, "ai:run")
    service = SalesCopilotService()
    res = service.chat(
        db=db,
        user=current_user,
        message=payload.message,
        lead_id=payload.lead_id,
        history=payload.conversation_history,
    )
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="copilot_chat_invoked",
        resource_type="copilot",
        resource_id=str(payload.lead_id) if payload.lead_id else None,
        ip_address=request.client.host if request.client else None,
        details={"tools_invoked": res.get("tools_invoked", []), "token_usage": res.get("token_usage", {})},
    )
    db.commit()
    return CopilotChatResponse(**res)
