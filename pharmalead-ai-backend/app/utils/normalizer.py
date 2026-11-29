import re
from typing import Optional

ORG_SUFFIXES = (
    "private limited",
    "pvt ltd",
    "ltd",
    "limited",
    "llp",
    "inc",
    "hospital",
    "hospitals",
    "healthcare",
    "medical centre",
    "medical center",
    "pharma",
    "pharmaceuticals",
)

CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "blr": "Bengaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "madras": "Chennai",
    "chennai": "Chennai",
    "new delhi": "Delhi",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "pune": "Pune",
    "ahmedabad": "Ahmedabad",
    "kolkata": "Kolkata",
    "mysore": "Mysuru",
    "mysuru": "Mysuru",
    "shivamogga": "Shivamogga",
    "shimoga": "Shivamogga",
}


def normalize_email(email: Optional[str]) -> Optional[str]:
    if not email:
        return None
    cleaned = email.strip().lower()
    return cleaned or None


def normalize_phone(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) > 10 and digits.startswith("0"):
        digits = digits[1:]
    return digits or None


def normalize_org_name(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    for suffix in ORG_SUFFIXES:
        if cleaned.endswith(f" {suffix}"):
            cleaned = cleaned[: -(len(suffix) + 1)].strip()
    return cleaned


def normalize_city(city: Optional[str]) -> Optional[str]:
    if not city:
        return None
    key = re.sub(r"\s+", " ", city.strip().lower())
    return CITY_ALIASES.get(key, city.strip().title())


def compute_data_completeness(lead_dict: dict) -> float:
    tracked_fields = [
        "contact_name",
        "contact_email",
        "contact_phone",
        "organization_name",
        "organization_type",
        "city",
        "specialty",
        "therapeutic_area",
        "product_interest",
        "purchase_intent",
    ]
    present = 0
    for field in tracked_fields:
        val = lead_dict.get(field)
        if val is not None and str(val).strip() and str(val).strip().lower() != "unknown":
            present += 1
    return round(present / len(tracked_fields), 3)
