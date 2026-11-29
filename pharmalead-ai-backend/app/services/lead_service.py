from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.database.base import utcnow
from app.models.compliance import ConsentRecord
from app.models.lead import Lead, LeadChannel, LeadInteraction, LeadSource, LeadStatus
from app.models.organization import Organization, OrganizationType
from app.models.territory import Territory
from app.models.user import UserRole
from app.notifications.dispatcher import notify_roles
from app.schemas.lead import LeadCreateRequest, LeadInteractionCreate, LeadUpdateRequest
from app.security.consent import detect_patient_phi_risk
from app.services.duplicate_service import find_duplicate_candidates
from app.utils.csv_importer import parse_leads_csv
from app.utils.normalizer import (
    compute_data_completeness,
    normalize_city,
    normalize_email,
    normalize_org_name,
    normalize_phone,
)

ALLOWED_STATUS_TRANSITIONS = {
    LeadStatus.NEW: {LeadStatus.ENRICHED, LeadStatus.QUALIFIED, LeadStatus.LOST},
    LeadStatus.ENRICHED: {LeadStatus.QUALIFIED, LeadStatus.ASSIGNED, LeadStatus.LOST},
    LeadStatus.QUALIFIED: {LeadStatus.ASSIGNED, LeadStatus.CONTACTED, LeadStatus.LOST},
    LeadStatus.ASSIGNED: {LeadStatus.CONTACTED, LeadStatus.OPPORTUNITY, LeadStatus.LOST},
    LeadStatus.CONTACTED: {LeadStatus.OPPORTUNITY, LeadStatus.CONVERTED, LeadStatus.LOST},
    LeadStatus.OPPORTUNITY: {LeadStatus.CONVERTED, LeadStatus.LOST},
    LeadStatus.CONVERTED: set(),
    LeadStatus.LOST: {LeadStatus.ENRICHED},
}


def _resolve_org_type(raw_type: Optional[str]) -> OrganizationType:
    key = (raw_type or "other").strip().lower()
    for member in OrganizationType:
        if member.value == key:
            return member
    return OrganizationType.OTHER


def create_lead(
    db: Session,
    *,
    payload: LeadCreateRequest,
    actor_user_id: Optional[int],
) -> Tuple[Lead, List[dict]]:
    if payload.raw_inquiry_text:
        phi_found, phi_reason = detect_patient_phi_risk(payload.raw_inquiry_text)
        if phi_found:
            raise AppError(f"Compliance block: {phi_reason}", status_code=422)

    norm_email = normalize_email(str(payload.contact_email) if payload.contact_email else None)
    norm_phone = normalize_phone(payload.contact_phone)
    norm_city = normalize_city(payload.city)
    norm_org = normalize_org_name(payload.organization_name)

    # Link or create Organization from explicit user-provided data only
    org = (
        db.query(Organization)
        .filter(Organization.normalized_name == norm_org)
        .first()
    )
    if not org:
        org = Organization(
            name=payload.organization_name.strip(),
            normalized_name=norm_org,
            organization_type=_resolve_org_type(payload.organization_type),
            city=norm_city,
            state=payload.state,
            country=payload.country,
        )
        db.add(org)
        db.flush()

    # Resolve or create LeadSource
    source = db.query(LeadSource).filter(LeadSource.name == payload.source_name).first()
    if not source:
        source = LeadSource(name=payload.source_name, channel=payload.channel)
        db.add(source)
        db.flush()

    # Resolve Territory if city matches an active territory
    territory = None
    if norm_city:
        territory = (
            db.query(Territory)
            .filter(Territory.city.ilike(norm_city), Territory.is_active.is_(True))
            .first()
        )

    duplicates = find_duplicate_candidates(
        db,
        contact_email=norm_email,
        contact_phone=payload.contact_phone,
        organization_name=payload.organization_name,
        contact_name=payload.contact_name,
    )

    completeness = compute_data_completeness(
        {
            "contact_name": payload.contact_name,
            "contact_email": norm_email,
            "contact_phone": payload.contact_phone,
            "organization_name": payload.organization_name,
            "organization_type": payload.organization_type,
            "city": norm_city,
            "specialty": payload.specialty,
            "therapeutic_area": payload.therapeutic_area,
            "product_interest": payload.product_interest,
            "purchase_intent": payload.purchase_intent,
        }
    )

    lead = Lead(
        organization_id=org.id,
        lead_source_id=source.id,
        territory_id=territory.id if territory else None,
        created_by_user_id=actor_user_id,
        contact_name=payload.contact_name.strip(),
        contact_role=payload.contact_role,
        contact_email=norm_email,
        contact_phone=payload.contact_phone,
        normalized_phone=norm_phone,
        organization_name=payload.organization_name.strip(),
        organization_type=_resolve_org_type(payload.organization_type).value,
        city=norm_city,
        state=payload.state,
        country=payload.country,
        specialty=payload.specialty,
        therapeutic_area=payload.therapeutic_area,
        product_interest=payload.product_interest,
        purchase_intent=(payload.purchase_intent or "medium").lower(),
        estimated_annual_value=payload.estimated_annual_value,
        engagement_count=payload.engagement_count,
        raw_inquiry_text=payload.raw_inquiry_text,
        data_completeness=completeness,
        enrichment_confidence=0.75 if completeness >= 0.7 else 0.5,
        status=LeadStatus.NEW,
        is_duplicate_flagged=len(duplicates) > 0,
        duplicate_of_lead_id=duplicates[0]["candidate_lead_id"] if duplicates else None,
        duplicate_review_status="pending_review" if duplicates else None,
    )
    db.add(lead)
    db.flush()

    db.add(
        ConsentRecord(
            lead_id=lead.id,
            purpose="commercial_outreach",
            consent_given=payload.promotional_consent,
            channel=payload.channel.value,
            recorded_by_user_id=actor_user_id,
            evidence_reference=f"intake:{payload.channel.value}",
        )
    )

    notify_roles(
        db,
        [UserRole.ADMIN, UserRole.SALES_MANAGER],
        notification_type="new_lead",
        severity="info",
        title=f"New Lead Captured: {lead.organization_name}",
        message=f"Channel '{payload.channel.value}' captured inquiry from {lead.contact_name} ({lead.city or 'Unspecified'}).",
        lead_id=lead.id,
    )

    db.commit()
    db.refresh(lead)
    return lead, duplicates


def update_lead(db: Session, *, lead_id: int, payload: LeadUpdateRequest) -> Lead:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise NotFoundError("Lead", lead_id)

    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] is not None:
        new_status = data["status"]
        if new_status != lead.status:
            allowed = ALLOWED_STATUS_TRANSITIONS.get(lead.status, set())
            if new_status not in allowed:
                raise ConflictError(
                    f"Invalid lifecycle transition from '{lead.status.value}' to '{new_status.value}'."
                )

    for key, val in data.items():
        if key == "contact_email" and val is not None:
            setattr(lead, key, normalize_email(str(val)))
        elif key == "contact_phone" and val is not None:
            lead.contact_phone = val
            lead.normalized_phone = normalize_phone(val)
        elif key == "city" and val is not None:
            lead.city = normalize_city(val)
        else:
            setattr(lead, key, val)

    lead.data_completeness = compute_data_completeness(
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
    db.commit()
    db.refresh(lead)
    return lead


def add_lead_interaction(
    db: Session,
    *,
    lead_id: int,
    actor_user_id: Optional[int],
    payload: LeadInteractionCreate,
) -> LeadInteraction:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise NotFoundError("Lead", lead_id)

    interaction = LeadInteraction(
        lead_id=lead.id,
        actor_user_id=actor_user_id,
        interaction_type=payload.interaction_type,
        channel=payload.channel,
        summary=payload.summary,
        outcome=payload.outcome,
    )
    lead.engagement_count += 1
    lead.last_contacted_at = utcnow()
    if lead.status == LeadStatus.ASSIGNED:
        lead.status = LeadStatus.CONTACTED
    db.add(interaction)
    db.commit()
    db.refresh(interaction)
    return interaction


def import_leads_csv_batch(
    db: Session, *, raw_bytes: bytes, actor_user_id: Optional[int]
) -> Dict[str, Any]:
    rows, errors = parse_leads_csv(raw_bytes)
    imported_ids: List[int] = []
    dup_count = 0

    for idx, row in enumerate(rows, start=1):
        try:
            est_val = float(row.get("estimated_annual_value") or 0.0)
        except ValueError:
            est_val = 0.0
        try:
            req = LeadCreateRequest(
                contact_name=row["contact_name"],
                contact_role=row.get("contact_role") or None,
                contact_email=row.get("contact_email") or None,
                contact_phone=row.get("contact_phone") or None,
                organization_name=row["organization_name"],
                organization_type=row.get("organization_type") or "hospital",
                city=row.get("city") or None,
                state=row.get("state") or None,
                country=row.get("country") or "India",
                specialty=row.get("specialty") or None,
                therapeutic_area=row.get("therapeutic_area") or None,
                product_interest=row.get("product_interest") or None,
                purchase_intent=row.get("purchase_intent") or "medium",
                estimated_annual_value=est_val,
                channel=LeadChannel.CSV_IMPORT,
                source_name="CSV Batch Import",
                raw_inquiry_text=row.get("raw_inquiry_text") or None,
                promotional_consent=str(row.get("promotional_consent", "")).lower() in {"true", "1", "yes"},
            )
            lead, dups = create_lead(db, payload=req, actor_user_id=actor_user_id)
            imported_ids.append(lead.id)
            if dups:
                dup_count += 1
        except Exception as exc:
            errors.append(f"Row {idx} ({row.get('organization_name')}): {exc}")

    return {
        "imported_count": len(imported_ids),
        "duplicate_flagged_count": dup_count,
        "rejected_count": len(errors),
        "errors": errors,
        "lead_ids": imported_ids,
    }
