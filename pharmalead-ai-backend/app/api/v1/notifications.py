from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.database.base import utcnow
from app.database.session import get_db
from app.models.compliance import Notification
from app.models.user import User
from app.schemas.copilot import NotificationResponse
from app.security.rbac import require_permission

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=List[NotificationResponse])
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[NotificationResponse]:
    require_permission(current_user, "notifications:read")
    rows = (
        db.query(Notification)
        .filter(Notification.recipient_user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
        .all()
    )
    return [NotificationResponse.model_validate(r) for r in rows]


@router.put("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    require_permission(current_user, "notifications:read")
    row = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.recipient_user_id == current_user.id,
        )
        .first()
    )
    if not row:
        raise NotFoundError("Notification", notification_id)
    row.is_read = True
    row.read_at = utcnow()
    db.commit()
    db.refresh(row)
    return NotificationResponse.model_validate(row)
