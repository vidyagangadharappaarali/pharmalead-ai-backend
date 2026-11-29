from sqlalchemy.orm import Session

from app.ai.scoring.explainability import build_explainable_score
from app.ai.scoring.ml_engine import LeadConversionMLPredictor
from app.ai.scoring.rule_engine import DEFAULT_THRESHOLDS, DEFAULT_WEIGHTS, evaluate_rule_score
from app.core.exceptions import NotFoundError
from app.models.lead import Lead, LeadInteraction, LeadStatus
from app.models.scoring import LeadScore, ScoringConfig, ScoringFactor
from app.models.user import UserRole
from app.notifications.dispatcher import notify_roles
from app.utils.normalizer import compute_data_completeness


def score_lead(db: Session, lead_id: int) -> LeadScore:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise NotFoundError("Lead", lead_id)

    config = (
        db.query(ScoringConfig)
        .filter(ScoringConfig.is_active.is_(True))
        .order_by(ScoringConfig.updated_at.desc())
        .first()
    )
    weights = config.weights if config else DEFAULT_WEIGHTS
    thresholds = config.priority_thresholds if config else DEFAULT_THRESHOLDS

    interaction_count = (
        db.query(LeadInteraction).filter(LeadInteraction.lead_id == lead.id).count()
    )
    completeness = lead.data_completeness or compute_data_completeness(
        {
            "contact_name": lead.contact_name,
            "contact_email": lead.contact_email,
            "contact_phone": lead.contact_phone,
            "organization_name": lead.organization_name,
            "organization_type": lead.organization_type,
            "city": lead.city,
            "specialty": lead.specialty,
            "therapeutic_area": lead.therapeutic_area,
            "product_interest": lead.product_interest,
            "purchase_intent": lead.purchase_intent,
        }
    )

    rule_score, factors = evaluate_rule_score(
        organization_type=lead.organization_type,
        product_interest=lead.product_interest,
        therapeutic_area=lead.therapeutic_area,
        estimated_annual_value=lead.estimated_annual_value,
        engagement_count=lead.engagement_count,
        purchase_intent=lead.purchase_intent,
        city=lead.city,
        interaction_count=interaction_count,
        weights=weights,
    )

    ml_predictor = LeadConversionMLPredictor()
    ml_prob, ml_importances = ml_predictor.predict_conversion_probability(
        {
            "organization_type": lead.organization_type,
            "therapeutic_area": lead.therapeutic_area or "Unknown",
            "purchase_intent": lead.purchase_intent,
            "city": lead.city or "Unknown",
            "estimated_annual_value": lead.estimated_annual_value,
            "engagement_count": lead.engagement_count,
            "interaction_count": interaction_count,
            "data_completeness": completeness,
        }
    )

    result = build_explainable_score(
        rule_score=rule_score,
        factors=factors,
        ml_probability=ml_prob,
        ml_importances=ml_importances,
        model_version=ml_predictor.model_version,
        data_completeness=completeness,
        thresholds=thresholds,
    )

    score_row = LeadScore(
        lead_id=lead.id,
        rule_score=result["rule_score"],
        ml_probability=result["ml_probability"],
        final_score=result["final_score"],
        priority_category=result["priority_category"],
        qualification_status=result["qualification_status"],
        scoring_method=result["scoring_method"],
        model_version=result["model_version"],
        confidence_score=result["confidence_score"],
        data_completeness=result["data_completeness"],
        recommended_next_action=result["recommended_next_action"],
        explanation_summary=result["explanation_summary"],
    )
    db.add(score_row)
    db.flush()

    for f in result["factors"]:
        db.add(
            ScoringFactor(
                lead_score_id=score_row.id,
                factor_name=f.factor_name,
                source_layer=f.source_layer,
                raw_value=f.raw_value,
                weight=f.weight,
                contribution_points=f.contribution_points,
                evidence=f.evidence,
            )
        )

    if result["qualification_status"] == "qualified" and lead.status in {
        LeadStatus.NEW,
        LeadStatus.ENRICHED,
    }:
        lead.status = LeadStatus.QUALIFIED

    if result["priority_category"] == "high":
        notify_roles(
            db,
            [UserRole.ADMIN, UserRole.SALES_MANAGER],
            notification_type="high_priority_lead",
            severity="high",
            title=f"High-Priority Lead: {lead.organization_name}",
            message=f"Lead #{lead.id} ({lead.therapeutic_area or 'General'}, {lead.city or 'Unknown'}) scored {result['final_score']:.1f}/100.",
            lead_id=lead.id,
        )

    db.commit()
    db.refresh(score_row)
    return score_row
