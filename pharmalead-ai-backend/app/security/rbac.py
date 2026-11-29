from typing import Iterable

from app.core.exceptions import ForbiddenError
from app.models.user import User, UserRole

ROLE_PERMISSIONS: dict[UserRole, set[str]] = {
    UserRole.ADMIN: {
        "users:read",
        "users:write",
        "audit:read",
        "scoring_config:read",
        "scoring_config:write",
        "leads:read",
        "leads:write",
        "leads:import",
        "ai:run",
        "assignments:recommend",
        "assignments:approve",
        "reps:read",
        "reps:write",
        "opportunities:read",
        "opportunities:write",
        "analytics:read",
        "notifications:read",
        "duplicates:merge",
    },
    UserRole.SALES_MANAGER: {
        "leads:read",
        "leads:write",
        "leads:import",
        "ai:run",
        "assignments:recommend",
        "assignments:approve",
        "reps:read",
        "reps:write",
        "opportunities:read",
        "opportunities:write",
        "analytics:read",
        "notifications:read",
        "duplicates:merge",
    },
    UserRole.SALES_REP: {
        "leads:read",
        "leads:write",
        "ai:run",
        "opportunities:read",
        "opportunities:write",
        "notifications:read",
        "reps:read",
    },
    UserRole.COMPLIANCE_OFFICER: {
        "leads:read",
        "audit:read",
        "analytics:read",
        "notifications:read",
        "scoring_config:read",
    },
    UserRole.ANALYST: {
        "leads:read",
        "analytics:read",
        "opportunities:read",
        "reps:read",
        "notifications:read",
    },
}


def require_roles(user: User, allowed_roles: Iterable[UserRole]) -> None:
    if user.role not in set(allowed_roles):
        raise ForbiddenError(
            f"Role '{user.role.value}' is not authorized to perform this operation."
        )


def require_permission(user: User, permission: str) -> None:
    allowed = ROLE_PERMISSIONS.get(user.role, set())
    if permission not in allowed:
        raise ForbiddenError(f"Missing required permission: '{permission}'.")
