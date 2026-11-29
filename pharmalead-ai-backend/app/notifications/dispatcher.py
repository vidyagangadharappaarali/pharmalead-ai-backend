from typing import Iterable, Optional

from sqlalchemy.orm import Session

from app.models.compliance import Notification
from app.models.user import User, UserRole


def create_notification(
    db: Session,
    recipient_user_id: int,
    notification_type: str,
    title: str,
    message: str,
    severity: str = "info",
    lead_id: Optional[int] = None,
) -> Notification:
    note = Notification(
        recipient_user_id=recipient_user_id,
        lead_id=lead_id,
        notification_type=notification_type,
        severity=severity,
        title=title,
        message=message,
    )
    db.add(note)
    return note


def notify_roles(
    db: Session,
    roles: Iterable[UserRole],
    notification_type: str,
    title: str,
    message: str,
    severity: str = "info",
    lead_id: Optional[int] = None,
) -> int:
    users = (
        db.query(User)
        .filter(User.role.in_(list(roles)), User.is_active.is_(True))
        .all()
    )
    for user in users:
        create_notification(
            db=db,
            recipient_user_id=user.id,
            notification_type=notification_type,
            title=title,
            message=message,
            severity=severity,
            lead_id=lead_id,
        )
    return len(users)
