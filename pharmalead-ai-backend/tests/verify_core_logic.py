"""Zero-dependency Python 3.11+ verification harness for core pure-Python domain engines."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.assignment.matcher import RepCandidateInput, rank_representative_candidates
from app.ai.scoring.explainability import build_explainable_score
from app.ai.scoring.rule_engine import evaluate_rule_score
from app.utils.csv_importer import parse_leads_csv
from app.utils.document_parser import rule_based_nlp_extract
from app.utils.normalizer import compute_data_completeness, normalize_city, normalize_org_name, normalize_phone


def run_all_checks() -> None:
    # 1. Normalization
    assert normalize_city("Bangalore") == "Bengaluru"
    assert normalize_phone("+91 98450-11223") == "9845011223"
    assert normalize_org_name("HCG Oncology Pvt Ltd") == "hcg oncology"

    # 2. NLP extraction (never invents missing fields)
    nlp = rule_based_nlp_extract("Urgent RFP for oncology immunotherapy from dr.rao@hcg.org +91 9845011223")
    assert nlp["therapeutic_area"] == "Oncology"
    assert nlp["purchase_intent"] == "high"
    assert nlp["contact_email"] == "dr.rao@hcg.org"

    # 3. Rule-based scoring + Explainability
    comp = compute_data_completeness(
        {
            "contact_name": "Dr. Rao",
            "contact_email": "dr.rao@hcg.org",
            "contact_phone": "9845011223",
            "organization_name": "HCG Oncology Center",
            "organization_type": "oncology_center",
            "city": "Bengaluru",
            "specialty": "Medical Oncology",
            "therapeutic_area": "Oncology",
            "product_interest": "Immuno-Onco mAb 400mg",
            "purchase_intent": "high",
        }
    )
    assert comp == 1.0
    rule_score, factors = evaluate_rule_score(
        organization_type="oncology_center",
        product_interest="Immuno-Onco mAb 400mg",
        therapeutic_area="Oncology",
        estimated_annual_value=3_200_000,
        engagement_count=4,
        purchase_intent="high",
        city="Bengaluru",
        interaction_count=2,
    )
    assert rule_score >= 80.0
    explained = build_explainable_score(
        rule_score=rule_score,
        factors=factors,
        ml_probability=None,
        ml_importances=None,
        model_version=None,
        data_completeness=comp,
    )
    assert explained["scoring_method"] == "rule_based_only"
    assert explained["priority_category"] == "high"
    assert explained["qualification_status"] == "qualified"

    # 4. Intelligent Assignment: Bengaluru Oncology matching
    reps = [
        RepCandidateInput(
            representative_id=1,
            rep_name="Dr. Ananya Rao",
            employee_code="REP-BLR-01",
            territory_city="Bengaluru",
            territory_state="Karnataka",
            territory_name="Bengaluru Metro",
            is_available=True,
            current_active_leads=4,
            max_active_leads=20,
            historical_conversion_rate=0.45,
            expertise_records=[
                {
                    "therapeutic_area": "Oncology",
                    "product_line": "Immuno-Onco mAb 400mg",
                    "customer_segment": "oncology_center",
                    "proficiency_score": 0.96,
                }
            ],
        ),
        RepCandidateInput(
            representative_id=2,
            rep_name="Rohan Kulkarni",
            employee_code="REP-MUM-02",
            territory_city="Mumbai",
            territory_state="Maharashtra",
            territory_name="Mumbai West",
            is_available=True,
            current_active_leads=2,
            max_active_leads=20,
            historical_conversion_rate=0.32,
            expertise_records=[
                {
                    "therapeutic_area": "Cardiology",
                    "product_line": "PCSK9 Lipid Biologic",
                    "customer_segment": "hospital",
                    "proficiency_score": 0.85,
                }
            ],
        ),
    ]
    ranked, _notes = rank_representative_candidates(
        lead_city="Bengaluru",
        lead_state="Karnataka",
        lead_therapeutic_area="Oncology",
        lead_product_interest="Immuno-Onco mAb 400mg",
        lead_org_type="oncology_center",
        candidates=reps,
    )
    assert ranked[0]["employee_code"] == "REP-BLR-01"
    assert ranked[0]["match_score"] > ranked[1]["match_score"]

    # 5. CSV parser
    rows, errs = parse_leads_csv(b"contact_name,organization_name,city\nDr. A,Apollo,Bengaluru\n")
    assert len(rows) == 1 and not errs

    print("ALL CORE PYTHON ENGINE CHECKS PASSED")


if __name__ == "__main__":
    run_all_checks()
