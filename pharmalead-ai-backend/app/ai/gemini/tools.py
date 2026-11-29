from typing import Any, Dict, List

from google.genai import types
from sqlalchemy.orm import Session

from app.models.assignment import Assignment
from app.models.lead import Lead, LeadInteraction
from app.models.opportunity import Opportunity
from app.models.scoring import LeadScore
from app.models.user import User, UserRole


def _can_access_lead(db: Session, user: User, lead: Lead) -> bool:
    if user.role in {
        UserRole.ADMIN,
        UserRole.SALES_MANAGER,
        UserRole.COMPLIANCE_OFFICER,
        UserRole.ANALYST,
    }:
        return True
    if user.sales_representative is None:
        return False
    rep = user.sales_representative
    active_assignment = (
        db.query(Assignment)
        .filter(Assignment.lead_id == lead.id, Assignment.representative_id == rep.id)
        .first()
    )
    return active_assignment is not None or (
        rep.territory_id is not None and lead.territory_id == rep.territory_id
    )


def get_copilot_tool_declarations() -> List[types.Tool]:
    return [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="get_authorized_lead_record",
                    description="Fetch authorized CRM lead details, organization, therapeutic interest, and recent interactions for a lead_id.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "lead_id": types.Schema(type=types.Type.INTEGER, description="Lead ID to inspect")
                        },
                        required=["lead_id"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_lead_scoring_explanation",
                    description="Fetch the latest explainable AI lead score and factor-by-factor contributions for a lead_id.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "lead_id": types.Schema(type=types.Type.INTEGER, description="Lead ID")
                        },
                        required=["lead_id"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_opportunity_risk_summary",
                    description="Fetch opportunity stage, estimated value, conversion probability, stalled status, and risk classification for a lead_id.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "lead_id": types.Schema(type=types.Type.INTEGER, description="Lead ID")
                        },
                        required=["lead_id"],
                    ),
                ),
            ]
        )
    ]


def execute_authorized_tool(db: Session, user: User, tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    lead_id = int(args.get("lead_id", 0))
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        return {"error": f"Lead {lead_id} not found."}
    if not _can_access_lead(db, user, lead):
        return {"error": f"User is not authorized to access lead {lead_id}."}

    if tool_name == "get_authorized_lead_record":
        interactions = (
            db.query(LeadInteraction)
            .filter(LeadInteraction.lead_id == lead.id)
            .order_by(LeadInteraction.occurred_at.desc())
            .limit(5)
            .all()
        )
        return {
            "lead_id": lead.id,
            "organization_name": lead.organization_name,
            "organization_type": lead.organization_type,
            "contact_name": lead.contact_name,
            "contact_role": lead.contact_role,
            "city": lead.city,
            "state": lead.state,
            "therapeutic_area": lead.therapeutic_area,
            "product_interest": lead.product_interest,
            "purchase_intent": lead.purchase_intent,
            "estimated_annual_value": lead.estimated_annual_value,
            "status": lead.status.value,
            "data_completeness": lead.data_completeness,
            "recent_interactions": [
                {
                    "type": i.interaction_type,
                    "channel": i.channel,
                    "summary": i.summary,
                    "outcome": i.outcome,
                }
                for i in interactions
            ],
        }

    if tool_name == "get_lead_scoring_explanation":
        score = (
            db.query(LeadScore)
            .filter(LeadScore.lead_id == lead.id)
            .order_by(LeadScore.created_at.desc())
            .first()
        )
        if not score:
            return {"lead_id": lead.id, "message": "Lead has not been scored yet."}
        return {
            "lead_id": lead.id,
            "final_score": score.final_score,
            "rule_score": score.rule_score,
            "ml_probability": score.ml_probability,
            "priority_category": score.priority_category,
            "qualification_status": score.qualification_status,
            "scoring_method": score.scoring_method,
            "confidence_score": score.confidence_score,
            "recommended_next_action": score.recommended_next_action,
            "explanation_summary": score.explanation_summary,
            "factors": [
                {
                    "factor": f.factor_name,
                    "layer": f.source_layer,
                    "points": f.contribution_points,
                    "evidence": f.evidence,
                }
                for f in score.factors
            ],
        }

    if tool_name == "get_opportunity_risk_summary":
        opps = db.query(Opportunity).filter(Opportunity.lead_id == lead.id).all()
        if not opps:
            return {"lead_id": lead.id, "opportunities": [], "message": "No opportunities created yet."}
        return {
            "lead_id": lead.id,
            "opportunities": [
                {
                    "opportunity_id": o.id,
                    "title": o.title,
                    "stage": o.stage.value,
                    "estimated_value": o.estimated_value,
                    "conversion_probability": o.conversion_probability,
                    "prediction_method": o.prediction_method,
                    "risk_classification": o.risk_classification,
                    "is_stalled": o.is_stalled,
                }
                for o in opps
            ],
        }

    return {"error": f"Unknown tool '{tool_name}'."}
