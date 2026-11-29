from datetime import datetime, timezone
from typing import Dict, Any

from sqlalchemy.orm import Session

from app.ai.prediction.opportunity_predictor import OpportunityPredictor
from app.core.exceptions import NotFoundError
from app.database.base import utcnow
from app.models.lead import Lead, LeadInteraction, LeadStatus
from app.models.opportunity import Opportunity, OpportunityStage
from app.models.scoring import LeadScore
from app.models.user import UserRole
from app.notifications.dispatcher import notify_roles
from app.schemas.opportunity import OpportunityCreateRequest, OpportunityUpdateRequest


def _refresh_opportunity_prediction(db: Session, opp: Opportunity) -> Dict[str, Any]:
    lead = opp.lead
    now = datetime.now(timezone.utc)
    created_at = lead.created_at if lead.created_at.tzinfo else lead.created_at.replace(tzinfo=timezone.utc)
    lead_age_days = max(0, (now - created_at).days)

    last_contact = lead.last_contacted_at or lead.created_at
    last_contact_aware = last_contact if last_contact.tzinfo else last_contact.replace(tzinfo=timezone.utc)
    days_since_contact = max(0, (now - last_contact_aware).days)

    interaction_count = (
        db.query(LeadInteraction).filter(LeadInteraction.lead_id == lead.id).count()
    )
    latest_score = (
        db.query(LeadScore)
        .filter(LeadScore.lead_id == lead.id)
        .order_by(LeadScore.created_at.desc())
        .first()
    )
    lead_score_val = latest_score.final_score if latest_score else 50.0

    predictor = OpportunityPredictor()
    pred = predictor.predict(
        stage=opp.stage.value,
        estimated_value=opp.estimated_value,
        engagement_count=lead.engagement_count,
        interaction_count=interaction_count,
        purchase_intent=lead.purchase_intent,
        lead_age_days=lead_age_days,
        days_since_last_contact=days_since_contact,
        lead_score_value=lead_score_val,
    )
    opp.conversion_probability = pred["conversion_probability"]
    opp.prediction_method = pred["prediction_method"]
    opp.risk_classification = pred["risk_classification"]
    opp.is_stalled = pred["is_stalled"]
    return pred


def create_opportunity(db: Session, payload: OpportunityCreateRequest) -> Opportunity:
    lead = db.query(Lead).filter(Lead.id == payload.lead_id).first()
    if not lead:
        raise NotFoundError("Lead", payload.lead_id)

    opp = Opportunity(
        lead_id=lead.id,
        assigned_rep_id=payload.assigned_rep_id,
        title=payload.title,
        stage=payload.stage,
        estimated_value=payload.estimated_value or lead.estimated_annual_value,
        expected_close_date=payload.expected_close_date,
    )
    db.add(opp)
    db.flush()

    pred = _refresh_opportunity_prediction(db, opp)
    if lead.status not in {LeadStatus.CONVERTED, LeadStatus.LOST}:
        lead.status = LeadStatus.OPPORTUNITY

    if pred["is_stalled"] or pred["risk_classification"] in {"high", "critical"}:
        notify_roles(
            db,
            [UserRole.ADMIN, UserRole.SALES_MANAGER],
            notification_type="opportunity_risk_alert",
            severity="warning",
            title=f"Opportunity Risk Alert: {opp.title}",
            message=f"Risk classified as {pred['risk_classification']} (prob {pred['conversion_probability']:.0%}).",
            lead_id=lead.id,
        )

    db.commit()
    db.refresh(opp)
    return opp


def update_opportunity(
    db: Session, *, opportunity_id: int, payload: OpportunityUpdateRequest
) -> Opportunity:
    opp = db.query(Opportunity).filter(Opportunity.id == opportunity_id).first()
    if not opp:
        raise NotFoundError("Opportunity", opportunity_id)

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(opp, k, v)

    if opp.stage == OpportunityStage.CONVERTED:
        opp.closed_at = utcnow()
        opp.lead.status = LeadStatus.CONVERTED
        opp.lead.converted_label = True
    elif opp.stage == OpportunityStage.LOST:
        opp.closed_at = utcnow()
        opp.lead.status = LeadStatus.LOST
        opp.lead.converted_label = False

    _refresh_opportunity_prediction(db, opp)
    db.commit()
    db.refresh(opp)
    return opp


def get_opportunity_intelligence(db: Session, opportunity_id: int) -> Dict[str, Any]:
    opp = db.query(Opportunity).filter(Opportunity.id == opportunity_id).first()
    if not opp:
        raise NotFoundError("Opportunity", opportunity_id)
    pred = _refresh_opportunity_prediction(db, opp)
    db.commit()
    return {"opportunity_id": opp.id, **pred}
