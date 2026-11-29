from typing import Dict, List


def summarize_factor_attributions(factors: List[dict]) -> Dict[str, object]:
    ordered = sorted(factors, key=lambda x: x.get("contribution_points", 0.0), reverse=True)
    return {
        "top_drivers": ordered[:3],
        "lowest_drivers": ordered[-2:] if len(ordered) >= 2 else ordered,
        "total_points": round(sum(f.get("contribution_points", 0.0) for f in ordered), 2),
    }
