import re
from typing import Tuple

from sqlalchemy.orm import Session

from app.models.compliance import ConsentRecord

PHI_RISK_PATTERNS = [
    re.compile(r"\b(ssn|aadhaar|patient\s+id|mrn|diagnosis|icd-?10|prescription\s+for\s+patient)\b", re.I),
]


def detect_patient_phi_risk(text: str) -> Tuple[bool, str]:
    """Ensure no real patient medical records or PII/PHI enter commercial B2B lead pipelines."""
    if not text:
        return False, ""
    for pattern in PHI_RISK_PATTERNS:
        match = pattern.search(text)
        if match:
            return True, f"Potential patient medical record indicator detected ('{match.group(0)}')."
    return False, ""


def has_promotional_consent(db: Session, lead_id: int, purpose: str = "commercial_outreach") -> bool:
    record = (
        db.query(ConsentRecord)
        .filter(ConsentRecord.lead_id == lead_id, ConsentRecord.purpose == purpose)
        .order_by(ConsentRecord.recorded_at.desc())
        .first()
    )
    return bool(record and record.consent_given)
