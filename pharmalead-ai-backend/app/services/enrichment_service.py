from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.ai.gemini.client import GeminiGateway
from app.ai.gemini.prompts import ENRICHMENT_SYSTEM_PROMPT
from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.models.lead import Lead, LeadStatus
from app.security.consent import detect_patient_phi_risk
from app.utils.document_parser import rule_based_nlp_extract
from app.utils.normalizer import (
    compute_data_completeness,
    normalize_city,
    normalize_email,
    normalize_phone,
)

ENRICHMENT_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "organization_name": {"type": "STRING", "nullable": True},
        "organization_type": {"type": "STRING", "nullable": True},
        "contact_name": {"type": "STRING", "nullable": True},
        "contact_role": {"type": "STRING", "nullable": True},
        "contact_email": {"type": "STRING", "nullable": True},
        "contact_phone": {"type": "STRING", "nullable": True},
        "city": {"type": "STRING", "nullable": True},
        "state": {"type": "STRING", "nullable": True},
        "specialty": {"type": "STRING", "nullable": True},
        "therapeutic_area": {"type": "STRING", "nullable": True},
        "product_interest": {"type": "STRING", "nullable": True},
        "purchase_intent": {"type": "STRING", "nullable": True},
        "missing_fields": {"type": "ARRAY", "items": {"type": "STRING"}},
        "confidence": {"type": "NUMBER"},
        "notes": {"type": "STRING"},
    },
    "required": ["missing_fields", "confidence", "notes"],
}


def enrich_lead_record(
    db: Session,
    *,
    lead_id: int,
    supplemental_text: Optional[str] = None,
    use_gemini: bool = True,
) -> Dict[str, Any]:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise NotFoundError("Lead", lead_id)

    combined_text = "\n".join(p for p in [lead.raw_inquiry_text, supplemental_text] if p).strip()
    phi_found, phi_reason = detect_patient_phi_risk(combined_text)
    if phi_found:
        raise AppError(f"Compliance block: {phi_reason}", status_code=422)

    extracted = rule_based_nlp_extract(combined_text)
    confidence = 0.65 if extracted else 0.40
    method = "deterministic_nlp"
    missing_fields: List[str] = []
    notes = "Normalized and extracted fields from deterministic NLP rules."

    settings = get_settings()
    if use_gemini and combined_text and settings.GEMINI_API_KEY and not settings.GEMINI_API_KEY.startswith("YOUR_"):
        gateway = GeminiGateway()
        prompt = (
            f"Existing CRM snapshot:\n"
            f"- organization_name: {lead.organization_name}\n"
            f"- contact_name: {lead.contact_name}\n"
            f"- city: {lead.city}\n"
            f"Unstructured inquiry / document text:\n{combined_text}"
        )
        ai_data, _usage = gateway.generate_structured_json(
            system_instruction=ENRICHMENT_SYSTEM_PROMPT,
            prompt=prompt,
            response_schema=ENRICHMENT_SCHEMA,
        )
        for key in [
            "organization_type",
            "contact_role",
            "contact_email",
            "contact_phone",
            "city",
            "state",
            "specialty",
            "therapeutic_area",
            "product_interest",
            "purchase_intent",
        ]:
            if ai_data.get(key):
                extracted[key] = ai_data[key]
        confidence = float(ai_data.get("confidence", 0.8))
        missing_fields = list(ai_data.get("missing_fields", []))
        notes = str(ai_data.get("notes", "Enriched via Gemini structured extraction."))
        method = "gemini_structured_nlp"

    # Apply strictly non-empty normalized enrichments without overwriting verified fields with nulls
    if extracted.get("contact_email") and not lead.contact_email:
        lead.contact_email = normalize_email(extracted["contact_email"])
    if extracted.get("contact_phone") and not lead.contact_phone:
        lead.contact_phone = extracted["contact_phone"]
        lead.normalized_phone = normalize_phone(extracted["contact_phone"])
    if extracted.get("city") and not lead.city:
        lead.city = normalize_city(extracted["city"])
    for attr in ["organization_type", "contact_role", "state", "specialty", "therapeutic_area", "product_interest"]:
        if extracted.get(attr) and not getattr(lead, attr):
            setattr(lead, attr, extracted[attr])
    if extracted.get("purchase_intent") and lead.purchase_intent == "unknown":
        lead.purchase_intent = str(extracted["purchase_intent"]).lower()

    completeness = compute_data_completeness(
        {
            "contact_name": lead.contact_name,
            "contact_email": lead.contact_email,
            "contact_phone": lead.contact_phone,
            "organization_name": lead.organization_name,
            "organization_type": lead.organization_type,
            "city": lead.city,
            "specialty": lead.specialty,
            "therapeutic_area": lead.therapeutic_area,
            "product_interest": lead.product_interest,
            "purchase_intent": lead.purchase_intent,
        }
    )
    lead.enrichment_confidence = round(min(1.0, max(0.0, confidence)), 3)
    lead.data_completeness = completeness
    lead.enrichment_metadata = {
        **(lead.enrichment_metadata or {}),
        "last_enrichment_method": method,
        "extracted": extracted,
        "missing_fields": missing_fields,
    }
    if lead.status == LeadStatus.NEW:
        lead.status = LeadStatus.ENRICHED

    db.commit()
    db.refresh(lead)

    return {
        "lead_id": lead.id,
        "extracted_fields": extracted,
        "missing_fields": missing_fields,
        "confidence": lead.enrichment_confidence,
        "method": method,
        "notes": notes,
    }
