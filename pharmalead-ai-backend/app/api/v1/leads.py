from typing import List, Optional

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.database.session import get_db
from app.models.assignment import Assignment
from app.models.lead import Lead, LeadChannel
from app.models.user import User, UserRole
from app.repositories.audit_repo import record_audit_log
from app.repositories.lead_repo import get_lead_by_id, list_leads_filtered
from app.schemas.lead import (
    CSVImportResult,
    DuplicateCandidate,
    LeadCreateRequest,
    LeadCreateResult,
    LeadInteractionCreate,
    LeadResponse,
    LeadUpdateRequest,
)
from app.security.rbac import require_permission
from app.services.duplicate_service import find_duplicate_candidates
from app.services.enrichment_service import enrich_lead_record
from app.services.lead_service import (
    add_lead_interaction,
    create_lead,
    import_leads_csv_batch,
    update_lead,
)
from app.utils.document_parser import extract_text_from_upload, rule_based_nlp_extract

router = APIRouter(prefix="/leads", tags=["Leads"])


def _enforce_lead_scope(db: Session, user: User, lead: Lead) -> None:
    if user.role in {
        UserRole.ADMIN,
        UserRole.SALES_MANAGER,
        UserRole.COMPLIANCE_OFFICER,
        UserRole.ANALYST,
    }:
        return
    if user.sales_representative is None:
        return
    rep = user.sales_representative
    assigned = (
        db.query(Assignment)
        .filter(Assignment.lead_id == lead.id, Assignment.representative_id == rep.id)
        .first()
    )
    if not assigned and rep.territory_id != lead.territory_id:
        from app.core.exceptions import ForbiddenError

        raise ForbiddenError("You are not authorized to access leads outside your territory or assignment.")


@router.get("", response_model=List[LeadResponse])
def list_leads(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    territory_id: Optional[int] = None,
    therapeutic_area: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[LeadResponse]:
    require_permission(current_user, "leads:read")
    eff_territory = territory_id
    if current_user.role == UserRole.SALES_REP and current_user.sales_representative:
        eff_territory = current_user.sales_representative.territory_id or territory_id
    leads = list_leads_filtered(
        db,
        status=status_filter,
        territory_id=eff_territory,
        therapeutic_area=therapeutic_area,
        limit=limit,
        offset=offset,
    )
    return [LeadResponse.model_validate(l) for l in leads]


@router.post("", response_model=LeadCreateResult, status_code=status.HTTP_201_CREATED)
def register_lead(
    payload: LeadCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeadCreateResult:
    require_permission(current_user, "leads:write")
    lead, duplicates = create_lead(db, payload=payload, actor_user_id=current_user.id)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="lead_created",
        resource_type="lead",
        resource_id=str(lead.id),
        ip_address=request.client.host if request.client else None,
        details={"channel": payload.channel.value, "duplicate_count": len(duplicates)},
    )
    db.commit()
    return LeadCreateResult(
        lead=LeadResponse.model_validate(lead),
        potential_duplicates=[DuplicateCandidate(**d) for d in duplicates],
    )


@router.get("/{lead_id}", response_model=LeadResponse)
def get_lead(
    lead_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeadResponse:
    require_permission(current_user, "leads:read")
    lead = get_lead_by_id(db, lead_id)
    if not lead:
        raise NotFoundError("Lead", lead_id)
    _enforce_lead_scope(db, current_user, lead)
    return LeadResponse.model_validate(lead)


@router.put("/{lead_id}", response_model=LeadResponse)
def modify_lead(
    lead_id: int,
    payload: LeadUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeadResponse:
    require_permission(current_user, "leads:write")
    lead = get_lead_by_id(db, lead_id)
    if not lead:
        raise NotFoundError("Lead", lead_id)
    _enforce_lead_scope(db, current_user, lead)
    updated = update_lead(db, lead_id=lead_id, payload=payload)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="lead_updated",
        resource_type="lead",
        resource_id=str(lead_id),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return LeadResponse.model_validate(updated)


@router.post("/import", response_model=CSVImportResult)
async def import_leads_csv(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CSVImportResult:
    require_permission(current_user, "leads:import")
    settings = get_settings()
    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_BYTES:
        from app.core.exceptions import AppError

        raise AppError("Uploaded CSV exceeds maximum file size limit.", status_code=413)
    res = import_leads_csv_batch(db, raw_bytes=content, actor_user_id=current_user.id)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="leads_csv_imported",
        resource_type="lead",
        ip_address=request.client.host if request.client else None,
        details={"imported_count": res["imported_count"], "rejected_count": res["rejected_count"]},
    )
    db.commit()
    return CSVImportResult(**res)


@router.post("/upload-document", response_model=LeadCreateResult, status_code=status.HTTP_201_CREATED)
async def upload_business_card_or_document(
    request: Request,
    contact_name: str,
    organization_name: str,
    channel: LeadChannel = LeadChannel.DOCUMENT_UPLOAD,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LeadCreateResult:
    require_permission(current_user, "leads:write")
    settings = get_settings()
    raw = await file.read()
    extracted_text = extract_text_from_upload(file.filename or "document.txt", raw, settings.MAX_UPLOAD_BYTES)
    nlp = rule_based_nlp_extract(extracted_text)

    req = LeadCreateRequest(
        contact_name=contact_name,
        organization_name=organization_name,
        contact_email=nlp.get("contact_email"),
        contact_phone=nlp.get("contact_phone"),
        therapeutic_area=nlp.get("therapeutic_area"),
        purchase_intent=nlp.get("purchase_intent") or "medium",
        channel=channel,
        source_name="Document / Business Card Extraction",
        raw_inquiry_text=extracted_text[:4000],
    )
    lead, duplicates = create_lead(db, payload=req, actor_user_id=current_user.id)
    enrich_lead_record(db, lead_id=lead.id, supplemental_text=extracted_text[:4000], use_gemini=False)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="lead_document_uploaded",
        resource_type="lead",
        resource_id=str(lead.id),
        ip_address=request.client.host if request.client else None,
        details={"filename": file.filename},
    )
    db.commit()
    db.refresh(lead)
    return LeadCreateResult(
        lead=LeadResponse.model_validate(lead),
        potential_duplicates=[DuplicateCandidate(**d) for d in duplicates],
    )


@router.post("/{lead_id}/interactions", status_code=status.HTTP_201_CREATED)
def log_interaction(
    lead_id: int,
    payload: LeadInteractionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(current_user, "leads:write")
    interaction = add_lead_interaction(
        db, lead_id=lead_id, actor_user_id=current_user.id, payload=payload
    )
    return {"id": interaction.id, "lead_id": interaction.lead_id, "status": "logged"}


@router.get("/{lead_id}/duplicates", response_model=List[DuplicateCandidate])
def check_lead_duplicates(
    lead_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[DuplicateCandidate]:
    require_permission(current_user, "leads:read")
    lead = get_lead_by_id(db, lead_id)
    if not lead:
        raise NotFoundError("Lead", lead_id)
    dups = find_duplicate_candidates(
        db,
        contact_email=lead.contact_email,
        contact_phone=lead.contact_phone,
        organization_name=lead.organization_name,
        contact_name=lead.contact_name,
        exclude_lead_id=lead.id,
    )
    return [DuplicateCandidate(**d) for d in dups]


@router.post("/{lead_id}/merge/{target_lead_id}")
def approve_duplicate_merge(
    lead_id: int,
    target_lead_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(current_user, "duplicates:merge")
    dup_lead = get_lead_by_id(db, lead_id)
    target = get_lead_by_id(db, target_lead_id)
    if not dup_lead or not target:
        raise NotFoundError("Lead", lead_id if not dup_lead else target_lead_id)

    dup_lead.duplicate_of_lead_id = target.id
    dup_lead.duplicate_review_status = "merged_by_manager"
    dup_lead.is_duplicate_flagged = True
    target.engagement_count += dup_lead.engagement_count
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="duplicate_merged",
        resource_type="lead",
        resource_id=str(lead_id),
        ip_address=request.client.host if request.client else None,
        details={"merged_into_lead_id": target_lead_id},
    )
    db.commit()
    return {"status": "merged", "duplicate_lead_id": lead_id, "master_lead_id": target_lead_id}
