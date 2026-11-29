from typing import List

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.database.session import get_db
from app.models.assignment import Assignment
from app.models.user import User
from app.repositories.audit_repo import record_audit_log
from app.schemas.assignment import (
    AssignmentApproveRequest,
    AssignmentRecommendResponse,
    AssignmentResponse,
)
from app.security.rbac import require_permission
from app.services.assignment_service import (
    assign_lead_to_representative,
    recommend_assignments_for_lead,
)

router = APIRouter(prefix="/assignments", tags=["Intelligent Assignment"])


@router.post("/recommend/{lead_id}", response_model=AssignmentRecommendResponse)
def recommend_assignment(
    lead_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AssignmentRecommendResponse:
    require_permission(current_user, "assignments:recommend")
    res = recommend_assignments_for_lead(db, lead_id=lead_id)
    return AssignmentRecommendResponse(**res)


@router.post("/assign/{lead_id}", response_model=AssignmentResponse)
def assign_lead(
    lead_id: int,
    payload: AssignmentApproveRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AssignmentResponse:
    require_permission(current_user, "assignments:approve")
    assignment = assign_lead_to_representative(
        db,
        lead_id=lead_id,
        representative_id=payload.representative_id,
        approver_user_id=current_user.id,
        manager_approved=payload.manager_approved,
        notes=payload.notes,
    )
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="lead_assigned",
        resource_type="assignment",
        resource_id=str(assignment.id),
        ip_address=request.client.host if request.client else None,
        details={"lead_id": lead_id, "representative_id": payload.representative_id},
    )
    db.commit()
    return AssignmentResponse.model_validate(assignment)


@router.get("", response_model=List[AssignmentResponse])
def list_assignments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[AssignmentResponse]:
    require_permission(current_user, "leads:read")
    rows = db.query(Assignment).order_by(Assignment.created_at.desc()).limit(200).all()
    return [AssignmentResponse.model_validate(r) for r in rows]
