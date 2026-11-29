"""Generate a realistic synthetic pharmaceutical B2B lead & opportunity dataset.

Run:
    python3 backend/datasets/generate_dataset.py
"""
import csv
import random
from pathlib import Path

RNG = random.Random(2026)

ORGS = [
    ("Manipal Comprehensive Cancer Care", "oncology_center", "Bengaluru", "Karnataka"),
    ("Apollo Specialty Hospital", "hospital", "Bengaluru", "Karnataka"),
    ("Narayana Health City", "hospital", "Bengaluru", "Karnataka"),
    ("HCG Oncology Center", "oncology_center", "Bengaluru", "Karnataka"),
    ("Fortis Memorial Institute", "hospital", "Mumbai", "Maharashtra"),
    ("Tata Memorial Clinical Unit", "oncology_center", "Mumbai", "Maharashtra"),
    ("KIMS Healthcare Group", "hospital", "Hyderabad", "Telangana"),
    ("MedPlus Regional Distributors", "distributor", "Hyderabad", "Telangana"),
    ("CMC Vellore Pharmacy", "hospital", "Chennai", "Tamil Nadu"),
    ("Max Super Speciality", "hospital", "Delhi", "Delhi"),
    ("Sahyadri Diagnostics & Clinics", "clinic", "Pune", "Maharashtra"),
    ("Malnad Regional Medical Supply", "distributor", "Shivamogga", "Karnataka"),
    ("Kaveri Care Polyclinic", "clinic", "Mysuru", "Karnataka"),
]

AREAS_PRODUCTS = [
    ("Oncology", "Immuno-Onco mAb 400mg"),
    ("Oncology", "Targeted Kinase Inhibitor 150mg"),
    ("Cardiology", "PCSK9 Lipid Biologic"),
    ("Cardiology", "Dual Antiplatelet Formulation"),
    ("Diabetology", "GLP-1 Weekly Peptide"),
    ("Immunology", "Anti-IL17 Biologic"),
    ("Neurology", "CGRP Migraine Biologic"),
    ("Anti-Infectives", "Carbapenem ICU Parenteral"),
]

INTENTS = ["urgent", "high", "medium", "low"]
STAGES = ["discovery", "evaluation", "proposal", "negotiation"]
CHANNELS = ["website_form", "event_registration", "distributor_registration", "manual", "business_card"]


def generate_rows(n: int = 300) -> list[dict]:
    rows = []
    for i in range(1, n + 1):
        org_name, org_type, city, state = RNG.choice(ORGS)
        area, product = RNG.choice(AREAS_PRODUCTS)
        intent = RNG.choices(INTENTS, weights=[0.18, 0.34, 0.33, 0.15])[0]
        stage = RNG.choice(STAGES)
        est_value = round(RNG.uniform(250_000, 4_800_000), -3)
        engagement = RNG.randint(1, 8)
        interactions = RNG.randint(0, 6)
        completeness = round(RNG.uniform(0.55, 1.0), 2)
        lead_age_days = RNG.randint(1, 45)
        days_since_contact = RNG.randint(0, min(25, lead_age_days))
        lead_score = round(
            min(
                98.0,
                max(
                    22.0,
                    32.0
                    + (22.0 if org_type in {"oncology_center", "hospital"} else 10.0)
                    + (18.0 if intent in {"urgent", "high"} else 6.0)
                    + min(15.0, engagement * 2.1)
                    + (8.0 if est_value >= 1_500_000 else 3.0)
                    + RNG.gauss(0, 6),
                ),
            ),
            1,
        )

        # Ground-truth conversion propensity with realistic stochastic noise
        logit = (
            -1.4
            + (0.9 if org_type in {"oncology_center", "hospital"} else 0.1)
            + (1.1 if intent in {"urgent", "high"} else -0.3)
            + 0.22 * interactions
            + (0.02 * (lead_score - 50))
            + (0.7 if stage in {"proposal", "negotiation"} else -0.2)
            - (0.8 if days_since_contact >= 14 else 0.0)
        )
        prob = 1.0 / (1.0 + (2.718281828 ** (-logit)))
        converted = 1 if RNG.random() < prob else 0

        rows.append(
            {
                "lead_ref": f"PL-{1000 + i}",
                "contact_name": f"Dr. Contact {i}",
                "contact_email": f"procurement.{i}@{org_name.lower().split()[0]}.org.in",
                "contact_phone": f"+91-98{RNG.randint(10000000, 99999999)}",
                "organization_name": f"{org_name} Unit {((i - 1) % 4) + 1}",
                "organization_type": org_type,
                "city": city,
                "state": state,
                "therapeutic_area": area,
                "product_interest": product,
                "purchase_intent": intent,
                "channel": RNG.choice(CHANNELS),
                "estimated_annual_value": int(est_value),
                "estimated_value": int(est_value),
                "engagement_count": engagement,
                "interaction_count": interactions,
                "data_completeness": completeness,
                "stage": stage,
                "lead_age_days": lead_age_days,
                "days_since_last_contact": days_since_contact,
                "lead_score": lead_score,
                "converted": converted,
            }
        )
    return rows


if __name__ == "__main__":
    out_path = Path(__file__).resolve().parent / "synthetic_pharma_leads.csv"
    data = generate_rows(300)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(data[0].keys()))
        writer.writeheader()
        writer.writerows(data)
    print(f"Generated {len(data)} synthetic pharma lead rows at {out_path}")
