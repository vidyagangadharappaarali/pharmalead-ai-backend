import io
import re
from typing import Dict, Optional

ALLOWED_TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json"}
ALLOWED_PDF_EXTENSIONS = {".pdf"}

THERAPEUTIC_KEYWORDS = {
    "oncology": ["oncology", "carcinoma", "chemotherapy", "immunotherapy", "tumor", "leukemia"],
    "cardiology": ["cardiology", "cardiac", "hypertension", "statin", "stent", "arrhythmia"],
    "neurology": ["neurology", "epilepsy", "migraine", "parkinson", "stroke"],
    "diabetology": ["diabetes", "insulin", "glp-1", "glycemic", "endocrinology"],
    "immunology": ["immunology", "autoimmune", "biologics", "rheumatoid", "mab"],
    "anti-infectives": ["antibiotic", "antiviral", "sepsis", "antimicrobial", "icu"],
}


def extract_text_from_upload(filename: str, content: bytes, max_bytes: int) -> str:
    from app.core.exceptions import AppError

    if len(content) > max_bytes:
        raise AppError(f"Uploaded file exceeds maximum allowed size ({max_bytes} bytes).", status_code=413)

    lower = (filename or "").lower()
    if any(lower.endswith(ext) for ext in ALLOWED_TEXT_EXTENSIONS):
        try:
            return content.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise AppError("Text document must be UTF-8 encoded.") from exc

    if any(lower.endswith(ext) for ext in ALLOWED_PDF_EXTENSIONS):
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(content))
            pages = [page.extract_text() or "" for page in reader.pages[:25]]
            return "\n".join(pages).strip()
        except Exception as exc:
            raise AppError("Failed to parse uploaded PDF document.") from exc

    raise AppError("Unsupported document type. Allowed: .pdf, .txt, .md, .csv, .json")


def rule_based_nlp_extract(text: str) -> Dict[str, Optional[str]]:
    """Deterministic NLP fallback/pre-extractor that never fabricates absent entities."""
    extracted: Dict[str, Optional[str]] = {}
    if not text:
        return extracted

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    if email_match:
        extracted["contact_email"] = email_match.group(0).lower()

    phone_match = re.search(r"(?:\+?91[-\s]?)?[6-9]\d{9}\b", text)
    if phone_match:
        extracted["contact_phone"] = phone_match.group(0)

    lower = text.lower()
    for area, keywords in THERAPEUTIC_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            extracted["therapeutic_area"] = area.title()
            break

    if any(w in lower for w in ["urgent", "rfp", "tender", "bulk order", "immediate procurement", "formulary"]):
        extracted["purchase_intent"] = "high"
    elif any(w in lower for w in ["evaluate", "sample", "pricing", "brochure", "demo"]):
        extracted["purchase_intent"] = "medium"

    return extracted
