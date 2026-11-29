from difflib import SequenceMatcher
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.lead import Lead
from app.utils.normalizer import normalize_email, normalize_org_name, normalize_phone

try:
    from rapidfuzz import fuzz

    def _fuzzy_ratio(a: str, b: str) -> float:
        return fuzz.token_set_ratio(a, b) / 100.0
except ImportError:

    def _fuzzy_ratio(a: str, b: str) -> float:
        return SequenceMatcher(None, a, b).ratio()


def find_duplicate_candidates(
    db: Session,
    *,
    contact_email: Optional[str],
    contact_phone: Optional[str],
    organization_name: str,
    contact_name: str,
    exclude_lead_id: Optional[int] = None,
) -> List[dict]:
    settings = get_settings()
    norm_email = normalize_email(contact_email)
    norm_phone = normalize_phone(contact_phone)
    norm_org = normalize_org_name(organization_name)
    norm_contact = (contact_name or "").strip().lower()

    existing_leads = db.query(Lead).all()
    candidates: List[dict] = []

    for existing in existing_leads:
        if exclude_lead_id is not None and existing.id == exclude_lead_id:
            continue

        reasons: List[str] = []
        score = 0.0

        ex_email = normalize_email(existing.contact_email)
        ex_phone = existing.normalized_phone or normalize_phone(existing.contact_phone)
        ex_org = normalize_org_name(existing.organization_name)
        ex_contact = (existing.contact_name or "").strip().lower()

        if norm_email and ex_email and norm_email == ex_email:
            score += 0.55
            reasons.append(f"Exact email match ({norm_email})")

        if norm_phone and ex_phone and norm_phone == ex_phone:
            score += 0.45
            reasons.append(f"Exact normalized phone match ({norm_phone})")

        org_sim = _fuzzy_ratio(norm_org, ex_org) if (norm_org and ex_org) else 0.0
        if org_sim >= 0.84:
            score += 0.35 * org_sim
            reasons.append(f"Organization fuzzy similarity {org_sim:.0%}")

        contact_sim = _fuzzy_ratio(norm_contact, ex_contact) if (norm_contact and ex_contact) else 0.0
        if contact_sim >= 0.85:
            score += 0.25 * contact_sim
            reasons.append(f"Contact name fuzzy similarity {contact_sim:.0%}")

        bounded_score = round(min(1.0, score), 3)
        if bounded_score >= settings.DUPLICATE_SIMILARITY_THRESHOLD or "Exact email match" in " ".join(reasons):
            candidates.append(
                {
                    "candidate_lead_id": existing.id,
                    "organization_name": existing.organization_name,
                    "contact_name": existing.contact_name,
                    "contact_email": existing.contact_email,
                    "similarity_score": bounded_score,
                    "match_reasons": reasons,
                }
            )

    candidates.sort(key=lambda c: c["similarity_score"], reverse=True)
    return candidates
