from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.compliance import AuditLog


def record_audit_log(
    db: Session,
    *,
    actor_user_id: Optional[int],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    status: str = "success",
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=ip_address,
        status=status,
        details=details or {},
    )
    db.add(entry)
    return entry
