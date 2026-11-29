from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.database.session import get_db
from app.models.opportunity import Opportunity, OpportunityStage
from app.models.user import User
from app.schemas.copilot import AnalyticsOverviewResponse
from app.security.rbac import require_permission
from app.services.analytics_service import (
    get_overview_analytics,
    get_representative_workload,
    get_territory_performance,
)

router = APIRouter(prefix="/analytics", tags=["Management Analytics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def analytics_overview(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    territory_id: Optional[int] = None,
    representative_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewResponse:
    require_permission(current_user, "analytics:read")
    data = get_overview_analytics(
        db,
        start_date=start_date,
        end_date=end_date,
        territory_id=territory_id,
        representative_id=representative_id,
    )
    return AnalyticsOverviewResponse(**data)


@router.get("/conversion")
def analytics_conversion(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    territory_id: Optional[int] = None,
    representative_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_permission(current_user, "analytics:read")
    overview = get_overview_analytics(
        db,
        start_date=start_date,
        end_date=end_date,
        territory_id=territory_id,
        representative_id=representative_id,
    )
    return {
        "total_leads": overview["total_leads"],
        "qualified_leads": overview["qualified_leads"],
        "conversion_rate": overview["conversion_rate"],
        "lead_source_effectiveness": overview["lead_source_effectiveness"],
    }


@router.get("/territories")
def analytics_territories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    require_permission(current_user, "analytics:read")
    return get_territory_performance(db)


@router.get("/representatives")
def analytics_representatives(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    require_permission(current_user, "analytics:read")
    return get_representative_workload(db)


@router.get("/pipeline")
def analytics_pipeline(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_permission(current_user, "analytics:read")
    opps = db.query(Opportunity).all()
    by_stage: Dict[str, Dict[str, Any]] = {}
    for stage in OpportunityStage:
        stage_opps = [o for o in opps if o.stage == stage]
        by_stage[stage.value] = {
            "count": len(stage_opps),
            "total_value": round(sum(o.estimated_value for o in stage_opps), 2),
            "weighted_value": round(
                sum(o.estimated_value * o.conversion_probability for o in stage_opps), 2
            ),
        }
    return {
        "total_opportunities": len(opps),
        "stalled_opportunities": sum(1 for o in opps if o.is_stalled),
        "stages": by_stage,
    }
