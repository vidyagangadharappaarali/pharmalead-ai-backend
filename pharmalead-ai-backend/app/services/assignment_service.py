from typing import List, Optional

from sqlalchemy.orm import Session

from app.ai.assignment.matcher import RepCandidateInput, rank_representative_candidates
from app.core.exceptions import ConflictError, NotFoundError
from app.database.base import utcnow
from app.models.assignment import Assignment, AssignmentStatus
from app.models.lead import Lead, LeadStatus
from app.models.sales_rep import SalesRepresentative
from app.models.user import UserRole
from app.notifications.dispatcher import create_notification, notify_roles


def recommend_assignments_for_lead(db: Session, *, lead_id: int) -> dict:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise NotFoundError("Lead", lead_id)

    reps = db.query(SalesRepresentative).all()
    candidate_inputs: List[RepCandidateInput] = []

    for rep in reps:
        has_rel = bool(lead.organization and lead.organization.is_existing_customer and rep.territory_id == lead.territory_id)
        candidate_inputs.append(
            RepCandidateInput(
                representative_id=rep.id,
                rep_name=rep.user.full_name if rep.user else rep.employee_code,
                employee_code=rep.employee_code,
                territory_city=rep.territory.city if rep.territory else None,
                territory_state=rep.territory.state if rep.territory else None,
                territory_name=rep.territory.name if rep.territory else None,
                is_available=rep.is_available,
                current_active_leads=rep.current_active_leads,
                max_active_leads=rep.max_active_leads,
                historical_conversion_rate=rep.historical_conversion_rate,
                expertise_records=[
                    {
                        "therapeutic_area": e.therapeutic_area,
                        "product_line": e.product_line,
                        "customer_segment": e.customer_segment,
                        "proficiency_score": e.proficiency_score,
                    }
                    for e in rep.expertise_areas
                ],
                has_existing_org_relationship=has_rel,
            )
        )

    ranked, eligibility_notes = rank_representative_candidates(
        lead_city=lead.city,
        lead_state=lead.state,
        lead_therapeutic_area=lead.therapeutic_area,
        lead_product_interest=lead.product_interest,
        lead_org_type=lead.organization_type,
        candidates=candidate_inputs,
    )

    top = ranked[0] if ranked else None
    if top:
        rec = Assignment(
            lead_id=lead.id,
            representative_id=top["representative_id"],
            status=AssignmentStatus.PENDING_APPROVAL,
            match_score=top["match_score"],
            score_breakdown=top["score_breakdown"],
            explanation=top["explanation"],
        )
        db.add(rec)
        notify_roles(
            db,
            [UserRole.ADMIN, UserRole.SALES_MANAGER],
            notification_type="assignment_recommendation",
            severity="info",
            title=f"Assignment Approval Needed: Lead #{lead.id}",
            message=f"Recommended {top['rep_name']} ({top['match_score']:.1f}/100) for {lead.organization_name}.",
            lead_id=lead.id,
        )
        db.commit()

    return {
        "lead_id": lead.id,
        "recommended_candidate": top,
        "ranked_candidates": ranked,
        "eligibility_notes": eligibility_notes,
    }


def assign_lead_to_representative(
    db: Session,
    *,
    lead_id: int,
    representative_id: int,
    approver_user_id: int,
    manager_approved: bool = True,
    notes: Optional[str] = None,
) -> Assignment:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise NotFoundError("Lead", lead_id)

    rep = db.query(SalesRepresentative).filter(SalesRepresentative.id == representative_id).first()
    if not rep:
        raise NotFoundError("SalesRepresentative", representative_id)

    # Prevent multiple representatives from being actively assigned to the same lead unintentionally
    existing_active = (
        db.query(Assignment)
        .filter(
            Assignment.lead_id == lead.id,
            Assignment.status == AssignmentStatus.ACTIVE,
        )
        .first()
    )
    if existing_active:
        raise ConflictError(
            f"Lead #{lead.id} already has an active assignment to representative #{existing_active.representative_id}. "
            "Reassign or deactivate the active assignment first."
        )

    if not rep.is_available or rep.current_active_leads >= rep.max_active_leads:
        raise ConflictError(
            f"Representative '{rep.employee_code}' is unavailable or at active lead capacity."
        )

    # Re-evaluate candidate breakdown for auditable record
    rec_result = recommend_assignments_for_lead(db, lead_id=lead.id)
    matched = next(
        (c for c in rec_result["ranked_candidates"] if c["representative_id"] == rep.id),
        None,
    )
    match_score = matched["match_score"] if matched else 50.0
    breakdown = matched["score_breakdown"] if matched else {}
    explanation = matched["explanation"] if matched else f"Manually assigned to {rep.employee_code}."
    if notes:
        explanation = f"{explanation} Manager note: {notes}"

    status = AssignmentStatus.ACTIVE if manager_approved else AssignmentStatus.PENDING_APPROVAL
    assignment = Assignment(
        lead_id=lead.id,
        representative_id=rep.id,
        approved_by_user_id=approver_user_id if manager_approved else None,
        status=status,
        match_score=match_score,
        score_breakdown=breakdown,
        explanation=explanation,
        assigned_at=utcnow() if manager_approved else None,
    )
    db.add(assignment)

    if manager_approved:
        rep.current_active_leads += 1
        if lead.status in {LeadStatus.NEW, LeadStatus.ENRICHED, LeadStatus.QUALIFIED}:
            lead.status = LeadStatus.ASSIGNED
        if rep.user_id:
            create_notification(
                db,
                recipient_user_id=rep.user_id,
                notification_type="lead_assigned",
                severity="info",
                title=f"New Assigned Lead: {lead.organization_name}",
                message=f"Assigned Lead #{lead.id} ({lead.therapeutic_area or 'General'}, {lead.city or 'N/A'}) — Match score {match_score:.1f}/100.",
                lead_id=lead.id,
            )

    db.commit()
    db.refresh(assignment)
    return assignment
