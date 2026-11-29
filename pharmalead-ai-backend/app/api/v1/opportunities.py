from typing import List

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.database.session import get_db
from app.models.opportunity import Opportunity
from app.models.user import User
from app.repositories.audit_repo import record_audit_log
from app.schemas.opportunity import (
    OpportunityCreateRequest,
    OpportunityPredictionOut,
    OpportunityResponse,
    OpportunityUpdateRequest,
)
from app.security.rbac import require_permission
from app.services.opportunity_service import (
    create_opportunity,
    get_opportunity_intelligence,
    update_opportunity,
)

router = APIRouter(prefix="/opportunities", tags=["Opportunities"])


@router.get("", response_model=List[OpportunityResponse])
def list_opportunities(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[OpportunityResponse]:
    require_permission(current_user, "opportunities:read")
    opps = db.query(Opportunity).order_by(Opportunity.updated_at.desc()).limit(200).all()
    return [OpportunityResponse.model_validate(o) for o in opps]


@router.post("", response_model=OpportunityResponse, status_code=status.HTTP_201_CREATED)
def create_new_opportunity(
    payload: OpportunityCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityResponse:
    require_permission(current_user, "opportunities:write")
    opp = create_opportunity(db, payload)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="opportunity_created",
        resource_type="opportunity",
        resource_id=str(opp.id),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return OpportunityResponse.model_validate(opp)


@router.put("/{opportunity_id}", response_model=OpportunityResponse)
def modify_opportunity(
    opportunity_id: int,
    payload: OpportunityUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityResponse:
    require_permission(current_user, "opportunities:write")
    opp = update_opportunity(db, opportunity_id=opportunity_id, payload=payload)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="opportunity_updated",
        resource_type="opportunity",
        resource_id=str(opp.id),
        ip_address=request.client.host if request.client else None,
        details={"stage": opp.stage.value},
    )
    db.commit()
    return OpportunityResponse.model_validate(opp)


@router.get("/{opportunity_id}/prediction", response_model=OpportunityPredictionOut)
def predict_opportunity(
    opportunity_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityPredictionOut:
    require_permission(current_user, "opportunities:read")
    data = get_opportunity_intelligence(db, opportunity_id)
    return OpportunityPredictionOut(**data)
