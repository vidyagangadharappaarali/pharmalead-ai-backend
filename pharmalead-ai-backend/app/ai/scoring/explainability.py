from typing import Dict, List, Optional

from app.ai.scoring.rule_engine import DEFAULT_THRESHOLDS, FactorContribution


def build_explainable_score(
    *,
    rule_score: float,
    factors: List[FactorContribution],
    ml_probability: Optional[float],
    ml_importances: Optional[Dict[str, float]],
    model_version: Optional[str],
    data_completeness: float,
    thresholds: Optional[Dict[str, float]] = None,
) -> dict:
    th = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    all_factors = list(factors)

    if ml_probability is not None:
        ml_score_100 = round(ml_probability * 100.0, 2)
        final_score = round(0.55 * rule_score + 0.45 * ml_score_100, 2)
        scoring_method = "hybrid_rule_plus_ml"
        all_factors.append(
            FactorContribution(
                factor_name="ml_conversion_prediction",
                source_layer="machine_learning",
                raw_value=f"{ml_probability:.2%}",
                weight=0.45,
                contribution_points=round(0.45 * ml_score_100, 2),
                evidence=(
                    f"Trained {model_version} predicted {ml_probability:.1%} conversion probability "
                    f"(top drivers: {', '.join(list((ml_importances or {}).keys())[:3]) or 'historical signals'})."
                ),
            )
        )
    else:
        final_score = rule_score
        scoring_method = "rule_based_only"

    if final_score >= th["high"]:
        priority = "high"
    elif final_score >= th["medium"]:
        priority = "medium"
    else:
        priority = "low"

    qualification_status = "qualified" if final_score >= th["qualified_min"] else "unqualified"

    # Confidence combines data completeness and whether ML confirmation is available
    confidence = round(min(0.98, 0.45 + 0.40 * data_completeness + (0.13 if ml_probability is not None else 0.0)), 3)

    top_positive = sorted(all_factors, key=lambda f: f.contribution_points, reverse=True)[:3]
    top_str = "; ".join(f"{f.factor_name} (+{f.contribution_points:.1f} pts)" for f in top_positive)

    if priority == "high":
        next_action = "Route immediately for Territory Manager approval and assign specialist representative within 4 hours."
    elif qualification_status == "qualified":
        next_action = "Schedule discovery qualification call and verify formulary/procurement timeline."
    else:
        next_action = "Enrich missing organization & therapeutic fields and place in educational medical-affairs nurture sequence."

    method_label = (
        f"Hybrid Rule + ML ({model_version})"
        if ml_probability is not None
        else "Configurable Rule-Based Engine (insufficient labeled ML records for hybrid blend)"
    )

    explanation_summary = (
        f"Final score {final_score:.1f}/100 ({priority.upper()} priority, {qualification_status}) "
        f"computed via {method_label}. Primary drivers: {top_str}. "
        f"Data completeness: {data_completeness:.0%}."
    )

    return {
        "rule_score": rule_score,
        "ml_probability": ml_probability,
        "final_score": final_score,
        "priority_category": priority,
        "qualification_status": qualification_status,
        "scoring_method": scoring_method,
        "model_version": model_version,
        "confidence_score": confidence,
        "data_completeness": data_completeness,
        "recommended_next_action": next_action,
        "explanation_summary": explanation_summary,
        "factors": all_factors,
    }
