from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai.scoring.rule_engine import DEFAULT_THRESHOLDS, DEFAULT_WEIGHTS
from app.api.v1.deps import get_current_user
from app.database.session import get_db
from app.models.compliance import AuditLog
from app.models.scoring import ScoringConfig
from app.models.user import User
from app.repositories.audit_repo import record_audit_log
from app.schemas.auth import UserResponse
from app.schemas.scoring import ScoringConfigUpdate
from app.security.rbac import require_permission

router = APIRouter(prefix="/admin", tags=["Administration & Compliance"])


@router.get("/users", response_model=List[UserResponse])
def list_users(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[UserResponse]:
    require_permission(current_user, "users:read")
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [UserResponse.model_validate(u) for u in users]


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    require_permission(current_user, "audit:read")
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500)).all()
    return [
        {
            "id": l.id,
            "actor_user_id": l.actor_user_id,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "status": l.status,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in logs
    ]


@router.get("/scoring-config")
def get_scoring_config(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_permission(current_user, "scoring_config:read")
    cfg = (
        db.query(ScoringConfig)
        .filter(ScoringConfig.is_active.is_(True))
        .order_by(ScoringConfig.updated_at.desc())
        .first()
    )
    if not cfg:
        return {
            "name": "default_pharma_rule_weights",
            "weights": DEFAULT_WEIGHTS,
            "priority_thresholds": DEFAULT_THRESHOLDS,
        }
    return {
        "id": cfg.id,
        "name": cfg.name,
        "weights": cfg.weights,
        "priority_thresholds": cfg.priority_thresholds,
        "updated_at": cfg.updated_at,
    }


@router.put("/scoring-config")
def update_scoring_config(
    payload: ScoringConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_permission(current_user, "scoring_config:write")
    db.query(ScoringConfig).update({"is_active": False})
    cfg = ScoringConfig(
        name="configured_pharma_weights",
        is_active=True,
        weights=payload.weights,
        priority_thresholds=payload.priority_thresholds,
        updated_by_user_id=current_user.id,
    )
    db.add(cfg)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        action="scoring_config_updated",
        resource_type="scoring_config",
        details={"weights": payload.weights, "thresholds": payload.priority_thresholds},
    )
    db.commit()
    db.refresh(cfg)
    return {
        "id": cfg.id,
        "name": cfg.name,
        "weights": cfg.weights,
        "priority_thresholds": cfg.priority_thresholds,
    }
