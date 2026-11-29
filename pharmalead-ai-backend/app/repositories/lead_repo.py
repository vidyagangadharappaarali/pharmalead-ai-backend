from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.lead import Lead


def get_lead_by_id(db: Session, lead_id: int) -> Optional[Lead]:
    return db.query(Lead).filter(Lead.id == lead_id).first()


def list_leads_filtered(
    db: Session,
    *,
    status: Optional[str] = None,
    territory_id: Optional[int] = None,
    therapeutic_area: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[Lead]:
    q = db.query(Lead)
    if status:
        q = q.filter(Lead.status == status)
    if territory_id is not None:
        q = q.filter(Lead.territory_id == territory_id)
    if therapeutic_area:
        q = q.filter(Lead.therapeutic_area.ilike(f"%{therapeutic_area}%"))
    return q.order_by(Lead.created_at.desc()).offset(offset).limit(limit).all()
