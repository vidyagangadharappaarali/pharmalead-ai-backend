from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.assignment import Assignment, AssignmentStatus
from app.models.lead import Lead, LeadSource, LeadStatus
from app.models.opportunity import Opportunity, OpportunityStage
from app.models.sales_rep import SalesRepresentative
from app.models.scoring import LeadScore
from app.models.territory import Territory


def _filtered_leads(
    db: Session,
    *,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    territory_id: Optional[int] = None,
    representative_id: Optional[int] = None,
) -> List[Lead]:
    q = db.query(Lead)
    if start_date:
        q = q.filter(Lead.created_at >= start_date)
    if end_date:
        q = q.filter(Lead.created_at <= end_date)
    if territory_id is not None:
        q = q.filter(Lead.territory_id == territory_id)
    if representative_id is not None:
        q = q.join(Assignment, Assignment.lead_id == Lead.id).filter(
            Assignment.representative_id == representative_id,
            Assignment.status == AssignmentStatus.ACTIVE,
        )
    return q.all()


def get_overview_analytics(
    db: Session,
    *,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    territory_id: Optional[int] = None,
    representative_id: Optional[int] = None,
) -> Dict[str, Any]:
    leads = _filtered_leads(
        db,
        start_date=start_date,
        end_date=end_date,
        territory_id=territory_id,
        representative_id=representative_id,
    )
    lead_ids = {l.id for l in leads}

    latest_scores: Dict[int, LeadScore] = {}
    if lead_ids:
        for s in db.query(LeadScore).filter(LeadScore.lead_id.in_(lead_ids)).order_by(LeadScore.created_at.asc()).all():
            latest_scores[s.lead_id] = s

    qualified = sum(1 for s in latest_scores.values() if s.qualification_status == "qualified")
    unqualified = sum(1 for s in latest_scores.values() if s.qualification_status == "unqualified")
    high_priority = sum(1 for s in latest_scores.values() if s.priority_category == "high")

    pending_assignments = (
        db.query(Assignment)
        .filter(Assignment.status == AssignmentStatus.PENDING_APPROVAL)
        .count()
    )

    active_assignments = (
        db.query(Assignment)
        .filter(Assignment.status == AssignmentStatus.ACTIVE, Assignment.assigned_at.isnot(None))
        .all()
    )
    durations_hours = []
    for a in active_assignments:
        if a.lead and a.assigned_at and a.lead.created_at:
            diff = (a.assigned_at.replace(tzinfo=None) - a.lead.created_at.replace(tzinfo=None)).total_seconds() / 3600.0
            durations_hours.append(max(0.0, diff))
    avg_assign_hrs = round(sum(durations_hours) / len(durations_hours), 2) if durations_hours else None

    opps = db.query(Opportunity).filter(Opportunity.lead_id.in_(lead_ids)).all() if lead_ids else []
    stalled_opps = sum(1 for o in opps if o.is_stalled)
    total_pipeline = round(sum(o.estimated_value for o in opps if o.stage != OpportunityStage.LOST), 2)
    weighted_pipeline = round(
        sum(o.estimated_value * o.conversion_probability for o in opps if o.stage != OpportunityStage.LOST),
        2,
    )

    converted = sum(1 for l in leads if l.status == LeadStatus.CONVERTED)
    conversion_rate = round(converted / len(leads), 4) if leads else 0.0

    # Lead source effectiveness
    sources = db.query(LeadSource).all()
    source_stats = []
    for src in sources:
        src_leads = [l for l in leads if l.lead_source_id == src.id]
        if not src_leads:
            continue
        src_conv = sum(1 for l in src_leads if l.status == LeadStatus.CONVERTED)
        source_stats.append(
            {
                "source_name": src.name,
                "channel": src.channel.value,
                "lead_count": len(src_leads),
                "converted_count": src_conv,
                "conversion_rate": round(src_conv / len(src_leads), 4),
            }
        )

    return {
        "total_leads": len(leads),
        "qualified_leads": qualified,
        "unqualified_leads": unqualified,
        "high_priority_leads": high_priority,
        "pending_assignments": pending_assignments,
        "average_assignment_hours": avg_assign_hrs,
        "opportunities_created": len(opps),
        "conversion_rate": conversion_rate,
        "stalled_opportunities": stalled_opps,
        "total_pipeline_value": total_pipeline,
        "weighted_pipeline_value": weighted_pipeline,
        "lead_source_effectiveness": source_stats,
    }


def get_territory_performance(db: Session) -> List[Dict[str, Any]]:
    territories = db.query(Territory).all()
    rows = []
    for t in territories:
        t_leads = db.query(Lead).filter(Lead.territory_id == t.id).all()
        converted = sum(1 for l in t_leads if l.status == LeadStatus.CONVERTED)
        lead_ids = [l.id for l in t_leads]
        opps = db.query(Opportunity).filter(Opportunity.lead_id.in_(lead_ids)).all() if lead_ids else []
        rows.append(
            {
                "territory_id": t.id,
                "code": t.code,
                "name": t.name,
                "city": t.city,
                "region": t.region,
                "lead_count": len(t_leads),
                "converted_count": converted,
                "conversion_rate": round(converted / len(t_leads), 4) if t_leads else 0.0,
                "pipeline_value": round(sum(o.estimated_value for o in opps), 2),
            }
        )
    return rows


def get_representative_workload(db: Session) -> List[Dict[str, Any]]:
    reps = db.query(SalesRepresentative).all()
    rows = []
    for r in reps:
        rows.append(
            {
                "representative_id": r.id,
                "employee_code": r.employee_code,
                "name": r.user.full_name if r.user else r.employee_code,
                "territory": r.territory.name if r.territory else None,
                "is_available": r.is_available,
                "current_active_leads": r.current_active_leads,
                "max_active_leads": r.max_active_leads,
                "utilization_rate": round(r.current_active_leads / max(1, r.max_active_leads), 3),
                "historical_conversion_rate": r.historical_conversion_rate,
            }
        )
    return rows
