from fastapi import APIRouter

from app.api.v1 import (
    frontend_compat,
    admin,
    ai,
    analytics,
    assignments,
    auth,
    leads,
    notifications,
    opportunities,
    representatives,
)

api_router = APIRouter()
# Register the frontend contract adapter before canonical routes so matching
# paths use camelCase request/response shapes expected by the supplied TSX.
api_router.include_router(frontend_compat.router)
api_router.include_router(auth.router)
api_router.include_router(leads.router)
api_router.include_router(ai.router)
api_router.include_router(assignments.router)
api_router.include_router(representatives.router)
api_router.include_router(opportunities.router)
api_router.include_router(analytics.router)
api_router.include_router(notifications.router)
api_router.include_router(admin.router)
