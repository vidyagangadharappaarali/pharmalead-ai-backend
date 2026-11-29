from dataclasses import dataclass
from typing import Dict, List

DEFAULT_WEIGHTS: Dict[str, float] = {
    "organization_type": 0.18,
    "product_interest": 0.14,
    "business_potential": 0.20,
    "engagement_level": 0.15,
    "purchase_intent": 0.18,
    "geographic_location": 0.08,
    "historical_interactions": 0.07,
}

DEFAULT_THRESHOLDS: Dict[str, float] = {
    "high": 75.0,
    "medium": 50.0,
    "qualified_min": 55.0,
}

ORG_TYPE_SCORES: Dict[str, float] = {
    "oncology_center": 1.0,
    "hospital": 0.92,
    "research_institute": 0.85,
    "distributor": 0.82,
    "pharmacy_chain": 0.78,
    "diagnostic_lab": 0.70,
    "clinic": 0.62,
    "other": 0.40,
}

INTENT_SCORES: Dict[str, float] = {
    "urgent": 1.0,
    "high": 0.92,
    "medium": 0.62,
    "low": 0.30,
    "unknown": 0.20,
}

TIER1_PHARMA_HUBS = {
    "bengaluru",
    "mumbai",
    "delhi",
    "hyderabad",
    "chennai",
    "pune",
    "ahmedabad",
    "kolkata",
}


@dataclass
class FactorContribution:
    factor_name: str
    source_layer: str
    raw_value: str
    weight: float
    contribution_points: float
    evidence: str


def evaluate_rule_score(
    *,
    organization_type: str,
    product_interest: str | None,
    therapeutic_area: str | None,
    estimated_annual_value: float,
    engagement_count: int,
    purchase_intent: str,
    city: str | None,
    interaction_count: int,
    weights: Dict[str, float] | None = None,
) -> tuple[float, List[FactorContribution]]:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    total_w = sum(w.values()) or 1.0
    norm_w = {k: v / total_w for k, v in w.items()}

    factors: List[FactorContribution] = []

    # 1. Organization type
    org_key = (organization_type or "other").lower().strip()
    org_ratio = ORG_TYPE_SCORES.get(org_key, 0.45)
    org_pts = round(org_ratio * norm_w["organization_type"] * 100.0, 2)
    factors.append(
        FactorContribution(
            factor_name="organization_type",
            source_layer="rule_based",
            raw_value=org_key,
            weight=round(norm_w["organization_type"], 4),
            contribution_points=org_pts,
            evidence=f"Organization type '{org_key}' carries segment suitability index {org_ratio:.2f}.",
        )
    )

    # 2. Product & therapeutic alignment
    has_product = bool(product_interest and product_interest.strip())
    has_area = bool(therapeutic_area and therapeutic_area.strip())
    prod_ratio = 1.0 if (has_product and has_area) else (0.65 if (has_product or has_area) else 0.20)
    prod_pts = round(prod_ratio * norm_w["product_interest"] * 100.0, 2)
    factors.append(
        FactorContribution(
            factor_name="product_interest",
            source_layer="rule_based",
            raw_value=f"{therapeutic_area or 'unspecified'} / {product_interest or 'unspecified'}",
            weight=round(norm_w["product_interest"], 4),
            contribution_points=prod_pts,
            evidence="Both therapeutic area and specific product line identified."
            if (has_product and has_area)
            else "Partial or unspecified product/therapeutic metadata reduces certainty.",
        )
    )

    # 3. Business potential (INR Lakhs / USD scaled conservatively against 50L / 5M benchmark)
    val = max(0.0, float(estimated_annual_value or 0.0))
    if val >= 2_500_000:
        biz_ratio = 1.0
    elif val >= 1_000_000:
        biz_ratio = 0.85
    elif val >= 300_000:
        biz_ratio = 0.65
    elif val > 0:
        biz_ratio = 0.45
    else:
        biz_ratio = 0.25
    biz_pts = round(biz_ratio * norm_w["business_potential"] * 100.0, 2)
    factors.append(
        FactorContribution(
            factor_name="business_potential",
            source_layer="rule_based",
            raw_value=f"{val:,.0f}",
            weight=round(norm_w["business_potential"], 4),
            contribution_points=biz_pts,
            evidence=f"Estimated annual procurement potential of {val:,.0f} yields {biz_ratio:.2f} tier factor.",
        )
    )

    # 4. Engagement level
    eng = max(0, int(engagement_count or 0))
    eng_ratio = min(1.0, 0.25 + 0.15 * min(eng, 5))
    eng_pts = round(eng_ratio * norm_w["engagement_level"] * 100.0, 2)
    factors.append(
        FactorContribution(
            factor_name="engagement_level",
            source_layer="rule_based",
            raw_value=str(eng),
            weight=round(norm_w["engagement_level"], 4),
            contribution_points=eng_pts,
            evidence=f"{eng} recorded buyer touchpoints / inquiries.",
        )
    )

    # 5. Purchase intent
    intent_key = (purchase_intent or "unknown").lower().strip()
    intent_ratio = INTENT_SCORES.get(intent_key, 0.30)
    intent_pts = round(intent_ratio * norm_w["purchase_intent"] * 100.0, 2)
    factors.append(
        FactorContribution(
            factor_name="purchase_intent",
            source_layer="rule_based",
            raw_value=intent_key,
            weight=round(norm_w["purchase_intent"], 4),
            contribution_points=intent_pts,
            evidence=f"Stated/extracted purchase intent classified as '{intent_key}'.",
        )
    )

    # 6. Geographic location
    city_norm = (city or "").strip().lower()
    geo_ratio = 0.95 if city_norm in TIER1_PHARMA_HUBS else (0.70 if city_norm else 0.30)
    geo_pts = round(geo_ratio * norm_w["geographic_location"] * 100.0, 2)
    factors.append(
        FactorContribution(
            factor_name="geographic_location",
            source_layer="rule_based",
            raw_value=city or "unspecified",
            weight=round(norm_w["geographic_location"], 4),
            contribution_points=geo_pts,
            evidence=(
                f"'{city}' is a primary pharmaceutical distribution and hospital hub."
                if city_norm in TIER1_PHARMA_HUBS
                else f"Location '{city or 'unspecified'}' scored at standard regional coverage."
            ),
        )
    )

    # 7. Historical interactions
    hist = max(0, int(interaction_count or 0))
    hist_ratio = min(1.0, 0.20 + 0.20 * min(hist, 4))
    hist_pts = round(hist_ratio * norm_w["historical_interactions"] * 100.0, 2)
    factors.append(
        FactorContribution(
            factor_name="historical_interactions",
            source_layer="rule_based",
            raw_value=str(hist),
            weight=round(norm_w["historical_interactions"], 4),
            contribution_points=hist_pts,
            evidence=f"{hist} logged historical CRM interactions on record.",
        )
    )

    rule_score = round(min(100.0, max(0.0, sum(f.contribution_points for f in factors))), 2)
    return rule_score, factors
