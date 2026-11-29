from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.database.session import get_db
from app.models.sales_rep import RepresentativeExpertise, SalesRepresentative
from app.models.user import User
from app.schemas.assignment import (
    RepCreateRequest,
    RepExpertiseIn,
    RepResponse,
    RepUpdateRequest,
)
from app.security.rbac import require_permission

router = APIRouter(prefix="/representatives", tags=["Sales Representatives"])


def _to_rep_response(rep: SalesRepresentative) -> RepResponse:
    return RepResponse(
        id=rep.id,
        user_id=rep.user_id,
        full_name=rep.user.full_name if rep.user else None,
        territory_id=rep.territory_id,
        territory_name=rep.territory.name if rep.territory else None,
        employee_code=rep.employee_code,
        is_available=rep.is_available,
        max_active_leads=rep.max_active_leads,
        current_active_leads=rep.current_active_leads,
        historical_conversion_rate=rep.historical_conversion_rate,
        expertise_areas=[
            RepExpertiseIn(
                therapeutic_area=e.therapeutic_area,
                product_line=e.product_line,
                customer_segment=e.customer_segment,
                proficiency_score=e.proficiency_score,
                years_experience=e.years_experience,
            )
            for e in rep.expertise_areas
        ],
    )


@router.get("", response_model=List[RepResponse])
def list_representatives(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[RepResponse]:
    require_permission(current_user, "reps:read")
    reps = db.query(SalesRepresentative).all()
    return [_to_rep_response(r) for r in reps]


@router.post("", response_model=RepResponse, status_code=status.HTTP_201_CREATED)
def create_representative(
    payload: RepCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepResponse:
    require_permission(current_user, "reps:write")
    rep = SalesRepresentative(
        user_id=payload.user_id,
        territory_id=payload.territory_id,
        employee_code=payload.employee_code,
        phone=payload.phone,
        is_available=payload.is_available,
        max_active_leads=payload.max_active_leads,
        historical_conversion_rate=payload.historical_conversion_rate,
    )
    db.add(rep)
    db.flush()
    for exp in payload.expertise_areas:
        db.add(
            RepresentativeExpertise(
                representative_id=rep.id,
                therapeutic_area=exp.therapeutic_area,
                product_line=exp.product_line,
                customer_segment=exp.customer_segment,
                proficiency_score=exp.proficiency_score,
                years_experience=exp.years_experience,
            )
        )
    db.commit()
    db.refresh(rep)
    return _to_rep_response(rep)


@router.put("/{rep_id}", response_model=RepResponse)
def update_representative(
    rep_id: int,
    payload: RepUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepResponse:
    require_permission(current_user, "reps:write")
    rep = db.query(SalesRepresentative).filter(SalesRepresentative.id == rep_id).first()
    if not rep:
        raise NotFoundError("SalesRepresentative", rep_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rep, k, v)
    db.commit()
    db.refresh(rep)
    return _to_rep_response(rep)
