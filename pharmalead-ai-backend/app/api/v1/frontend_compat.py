"""Compatibility API for the supplied PharmaLead AI TSX frontend.

The canonical API remains available. This adapter translates the frontend's
camelCase contract to the normalized database models and existing services.
"""
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.models.assignment import Assignment, AssignmentStatus
from app.models.lead import Lead, LeadChannel, LeadStatus
from app.models.sales_rep import SalesRepresentative
from app.models.scoring import LeadScore
from app.models.user import User, UserRole
from app.repositories.audit_repo import record_audit_log
from app.schemas.lead import LeadCreateRequest, LeadUpdateRequest
from app.security.jwt import create_access_token
from app.security.password import hash_password, verify_password
from app.services.lead_service import create_lead, update_lead
from app.services.scoring_service import score_lead
from app.services.assignment_service import assign_lead_to_representative
from app.ai.gemini.copilot import SalesCopilotService

router = APIRouter(tags=["Frontend compatibility"])

ROLE_MAP = {
    "admin": UserRole.ADMIN, "administrator": UserRole.ADMIN,
    "vp of sales": UserRole.ADMIN, "sales manager": UserRole.SALES_MANAGER,
    "manager": UserRole.SALES_MANAGER, "field rep": UserRole.SALES_REP,
    "sales rep": UserRole.SALES_REP, "sales_representative": UserRole.SALES_REP,
    "compliance officer": UserRole.COMPLIANCE_OFFICER,
    "analyst": UserRole.ANALYST,
}
ROLE_LABEL = {UserRole.ADMIN: "VP of Sales", UserRole.SALES_MANAGER: "Sales Manager",
              UserRole.SALES_REP: "Field Rep", UserRole.COMPLIANCE_OFFICER: "Compliance Officer",
              UserRole.ANALYST: "Analyst"}

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    full_name: Optional[str] = None
    role: Optional[str] = None

class LeadIn(BaseModel):
    organization: str = Field(min_length=2)
    orgType: Optional[str] = "hospital"
    contactName: str = Field(min_length=2)
    contactTitle: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    territory: Optional[str] = None
    source: Optional[str] = "Frontend"
    priority: Optional[str] = "Medium"
    productInterest: Any = None
    purchaseIntent: Optional[str] = "medium"
    estimatedValue: float = Field(default=0, ge=0)

class AssignmentIn(BaseModel):
    lead_id: str
    rep_id: int
    method: Optional[str] = "Manual"

class DecisionIn(BaseModel):
    decision: str

class ChatIn(BaseModel):
    message: str
    lead_id: Optional[str] = None

def _lead_id(value: str | int) -> int:
    try:
        return int(str(value).replace("LD-", ""))
    except ValueError:
        raise HTTPException(404, "Lead not found")

def _lead_out(l: Lead) -> dict:
    score = max(l.scores, key=lambda x: x.created_at) if l.scores else None
    rep_assignment = next((a for a in reversed(l.assignments) if a.status in {AssignmentStatus.ACTIVE, AssignmentStatus.APPROVED}), None)
    rep = rep_assignment.representative if rep_assignment else None
    return {
        "id": str(l.id), "organization": l.organization_name, "orgType": l.organization_type,
        "contactName": l.contact_name, "contactTitle": l.contact_role or "", "email": l.contact_email or "",
        "phone": l.contact_phone or "", "territory": l.territory.name if l.territory else (l.state or l.city or "Unassigned"),
        "source": l.lead_source.name if l.lead_source else "Direct Registration",
        "priority": (score.priority_category.title() if score else "Medium"),
        "productInterest": [l.product_interest] if l.product_interest else [],
        "purchaseIntent": l.purchase_intent, "estimatedValue": l.estimated_annual_value,
        "status": l.status.value.title(), "score": round(score.final_score) if score else 0,
        "assignedRepId": rep.id if rep else None, "createdAt": l.created_at.date().isoformat(),
        "aiExplanation": score.explanation_summary if score else "Not yet scored",
        "recommendedAction": score.recommended_next_action if score else "Run AI scoring",
        "scoringFactors": ([{"factor": f.factor_name, "score": round(f.contribution_points), "weight": f.weight} for f in score.factors] if score else []),
        "history": [], "stalledDays": 0,
    }

def _rep_out(r: SalesRepresentative) -> dict:
    active = r.current_active_leads
    return {"id": r.id, "name": r.user.full_name if r.user else "Sales representative",
            "title": "Sales Representative", "email": r.user.email if r.user else "",
            "avatar": (r.user.full_name[:2].upper() if r.user else "SR"),
            "territory": r.territory.name if r.territory else "Unassigned", "skills": [e.product_line for e in r.expertise_areas],
            "specializations": [e.therapeutic_area for e in r.expertise_areas],
            "workload": min(100, round(active / max(r.max_active_leads, 1) * 100)),
            "maxCapacity": r.max_active_leads, "activeAccounts": active,
            "availability": "Available" if r.is_available and active < r.max_active_leads else "At Capacity",
            "pipelineRevenue": 0}

@router.post("/auth/login")
def frontend_login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password) or not user.is_active:
        raise HTTPException(401, "Invalid email or password")
    token = create_access_token(subject=user.email, role=user.role.value, user_id=user.id)
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "name": user.full_name, "email": user.email, "role": ROLE_LABEL[user.role]}}

@router.post("/auth/register", status_code=201)
def frontend_register(payload: LoginIn, db: Session = Depends(get_db)):
    if not payload.full_name:
        raise HTTPException(422, "full_name is required")
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(409, "Email is already registered")
    role = ROLE_MAP.get((payload.role or "Field Rep").lower(), UserRole.SALES_REP)
    if role == UserRole.ADMIN and db.query(User).count() > 0:
        role = UserRole.SALES_MANAGER
    user = User(email=payload.email.lower(), full_name=payload.full_name.strip(), hashed_password=hash_password(payload.password), role=role)
    db.add(user); db.commit(); db.refresh(user)
    token = create_access_token(subject=user.email, role=user.role.value, user_id=user.id)
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "name": user.full_name, "email": user.email, "role": ROLE_LABEL[user.role]}}

@router.get("/leads")
def frontend_list_leads(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Lead).order_by(Lead.created_at.desc()).limit(500).all()
    return [_lead_out(x) for x in rows]

@router.post("/leads", status_code=201)
def frontend_create_lead(payload: LeadIn, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = payload.productInterest
    if isinstance(product, list): product = ", ".join(str(x) for x in product)
    req = LeadCreateRequest(contact_name=payload.contactName, contact_role=payload.contactTitle,
        contact_email=payload.email, contact_phone=payload.phone, organization_name=payload.organization,
        organization_type=(payload.orgType or "hospital").lower().replace(" ", "_"),
        state=payload.territory, therapeutic_area=product, product_interest=product,
        purchase_intent=payload.purchaseIntent or "medium", estimated_annual_value=payload.estimatedValue,
        channel=LeadChannel.MANUAL, source_name=payload.source or "Frontend")
    lead, _ = create_lead(db, payload=req, actor_user_id=current_user.id)
    record_audit_log(db, actor_user_id=current_user.id, action="lead_created", resource_type="lead", resource_id=str(lead.id), ip_address=request.client.host if request.client else None)
    db.commit(); db.refresh(lead)
    return _lead_out(lead)

@router.patch("/leads/{lead_id}")
def frontend_update_lead(lead_id: str, payload: dict[str, Any], request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lid = _lead_id(lead_id); lead = db.query(Lead).filter(Lead.id == lid).first()
    if not lead: raise HTTPException(404, "Lead not found")
    mapping = {"organization":"organization_name", "orgType":"organization_type", "contactName":"contact_name", "contactTitle":"contact_role", "email":"contact_email", "phone":"contact_phone", "productInterest":"product_interest", "purchaseIntent":"purchase_intent", "estimatedValue":"estimated_annual_value"}
    data = {mapping.get(k, k): v for k,v in payload.items() if k in set(mapping)|{"status","city","state","therapeutic_area"}}
    if isinstance(data.get("product_interest"), list): data["product_interest"] = ", ".join(data["product_interest"])
    if "status" in data:
        try: data["status"] = LeadStatus(data["status"].lower())
        except ValueError: data.pop("status")
    updated = update_lead(db, lead_id=lid, payload=LeadUpdateRequest(**data))
    record_audit_log(db, actor_user_id=current_user.id, action="lead_updated", resource_type="lead", resource_id=str(lid), ip_address=request.client.host if request.client else None)
    db.commit(); db.refresh(updated)
    return _lead_out(updated)

@router.get("/representatives")
def frontend_reps(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_rep_out(r) for r in db.query(SalesRepresentative).all()]

@router.post("/assignments", status_code=201)
def frontend_assign(payload: AssignmentIn, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lid = _lead_id(payload.lead_id)
    result = assign_lead_to_representative(db, lead_id=lid, representative_id=payload.rep_id, approver_user_id=current_user.id, manager_approved=True, notes=payload.method)
    db.commit(); db.refresh(result)
    return {"id": result.id, "lead_id": str(result.lead_id), "rep_id": result.representative_id, "status": result.status.value}

@router.post("/assignments/approvals/{approval_id}")
def frontend_approval(approval_id: str, payload: DecisionIn, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        numeric_id = int(approval_id.replace("APR-", ""))
    except ValueError:
        raise HTTPException(404, "Approval not found. Use the persisted assignment ID returned by POST /assignments.")
    row = db.query(Assignment).filter(Assignment.id == numeric_id).first()
    if not row: raise HTTPException(404, "Assignment approval not found")
    decision = payload.decision.strip().lower()
    if decision == "approved":
        row.status = AssignmentStatus.APPROVED; row.approved_by_user_id = current_user.id; row.assigned_at = datetime.now(timezone.utc)
    elif decision == "rejected": row.status = AssignmentStatus.REJECTED
    else: raise HTTPException(422, "decision must be Approved or Rejected")
    db.commit(); db.refresh(row)
    return {"id": row.id, "status": row.status.value, "decision": decision.title()}

@router.post("/ai/score/{lead_id}")
def frontend_score(lead_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lid = _lead_id(lead_id); score = score_lead(db, lid)
    lead = db.query(Lead).filter(Lead.id == lid).first()
    return {**_lead_out(lead), "score": round(score.final_score), "aiExplanation": score.explanation_summary,
            "recommendedAction": score.recommended_next_action,
            "scoringFactors": [{"factor": f.factor_name, "score": round(f.contribution_points), "weight": f.weight} for f in score.factors]}

@router.post("/ai/copilot/chat")
def frontend_copilot(payload: ChatIn, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lid = _lead_id(payload.lead_id) if payload.lead_id else None
    result = SalesCopilotService().chat(db=db, user=current_user, message=payload.message, lead_id=lid, history=[])
    reply = result.get("answer") or "I could not generate a response from the available account data."
    return {"reply": reply, **result}
