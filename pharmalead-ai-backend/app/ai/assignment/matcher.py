from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class RepCandidateInput:
    representative_id: int
    rep_name: str
    employee_code: str
    territory_city: Optional[str]
    territory_state: Optional[str]
    territory_name: Optional[str]
    is_available: bool
    current_active_leads: int
    max_active_leads: int
    historical_conversion_rate: float
    expertise_records: List[dict]
    has_existing_org_relationship: bool = False


def rank_representative_candidates(
    *,
    lead_city: Optional[str],
    lead_state: Optional[str],
    lead_therapeutic_area: Optional[str],
    lead_product_interest: Optional[str],
    lead_org_type: Optional[str],
    candidates: List[RepCandidateInput],
) -> Tuple[List[dict], List[str]]:
    """Evaluate eligibility, territory, therapeutic/product expertise, and workload balance."""
    eligibility_notes: List[str] = []
    ranked: List[dict] = []

    l_city = (lead_city or "").strip().lower()
    l_state = (lead_state or "").strip().lower()
    l_area = (lead_therapeutic_area or "").strip().lower()
    l_prod = (lead_product_interest or "").strip().lower()
    l_seg = (lead_org_type or "").strip().lower()

    for rep in candidates:
        if not rep.is_available:
            eligibility_notes.append(f"{rep.rep_name} ({rep.employee_code}) excluded: marked unavailable.")
            continue
        if rep.current_active_leads >= rep.max_active_leads:
            eligibility_notes.append(
                f"{rep.rep_name} ({rep.employee_code}) excluded: at capacity ({rep.current_active_leads}/{rep.max_active_leads})."
            )
            continue

        # 1. Territory matching (0 - 30 pts)
        r_city = (rep.territory_city or "").strip().lower()
        r_state = (rep.territory_state or "").strip().lower()
        if l_city and r_city == l_city:
            territory_score = 30.0
            territory_note = f"Exact city match ({rep.territory_city})"
        elif l_state and r_state == l_state:
            territory_score = 18.0
            territory_note = f"State-level coverage ({rep.territory_state})"
        else:
            territory_score = 5.0
            territory_note = f"Cross-territory fallback ({rep.territory_city or 'Unassigned'})"

        # 2. Therapeutic & Product expertise (0 - 35 pts)
        best_area_score = 0.0
        best_prod_score = 0.0
        best_seg_score = 0.0
        matched_expertise_label = "General portfolio"

        for exp in rep.expertise_records:
            e_area = (exp.get("therapeutic_area") or "").strip().lower()
            e_prod = (exp.get("product_line") or "").strip().lower()
            e_seg = (exp.get("customer_segment") or "").strip().lower()
            prof = float(exp.get("proficiency_score", 0.75))

            if l_area and (l_area in e_area or e_area in l_area):
                score = 22.0 * prof
                if score > best_area_score:
                    best_area_score = score
                    matched_expertise_label = exp.get("therapeutic_area", matched_expertise_label)

            if l_prod and (l_prod in e_prod or e_prod in l_prod):
                best_prod_score = max(best_prod_score, 13.0 * prof)

            if l_seg and (l_seg in e_seg or e_seg in l_seg):
                best_seg_score = max(best_seg_score, 10.0)

        expertise_score = round(best_area_score + best_prod_score, 2)

        # 3. Workload balance (0 - 15 pts)
        utilization = rep.current_active_leads / max(1, rep.max_active_leads)
        workload_score = round((1.0 - utilization) * 15.0, 2)

        # 4. Segment experience + relationship + conversion track record (0 - 20 pts)
        relationship_score = 5.0 if rep.has_existing_org_relationship else 0.0
        perf_score = round(min(1.0, max(0.0, rep.historical_conversion_rate)) * 10.0, 2)
        segment_score = round(min(10.0, best_seg_score * 0.5 + relationship_score), 2)

        total = round(min(100.0, territory_score + expertise_score + workload_score + perf_score + segment_score), 2)

        explanation = (
            f"Matched {rep.rep_name} ({rep.employee_code}) with score {total:.1f}/100: "
            f"{territory_note}; Therapeutic specialty '{matched_expertise_label}' "
            f"({expertise_score:.1f}/35 pts); Workload {rep.current_active_leads}/{rep.max_active_leads} "
            f"({workload_score:.1f}/15 pts); Historical conversion {rep.historical_conversion_rate:.0%}."
        )

        ranked.append(
            {
                "representative_id": rep.representative_id,
                "rep_name": rep.rep_name,
                "employee_code": rep.employee_code,
                "territory": rep.territory_name or rep.territory_city,
                "match_score": total,
                "score_breakdown": {
                    "territory_match": round(territory_score, 2),
                    "therapeutic_and_product_expertise": expertise_score,
                    "workload_balance": workload_score,
                    "segment_and_relationship": segment_score,
                    "historical_conversion": perf_score,
                },
                "explanation": explanation,
                "current_active_leads": rep.current_active_leads,
                "max_active_leads": rep.max_active_leads,
            }
        )

    ranked.sort(key=lambda r: r["match_score"], reverse=True)
    return ranked, eligibility_notes
