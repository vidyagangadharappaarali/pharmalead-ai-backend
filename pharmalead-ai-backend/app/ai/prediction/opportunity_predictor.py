import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np

from app.core.config import get_settings

STAGE_BASE_PROBABILITY = {
    "discovery": 0.25,
    "evaluation": 0.42,
    "proposal": 0.62,
    "negotiation": 0.78,
    "converted": 1.0,
    "lost": 0.0,
}


class OpportunityPredictor:
    def __init__(self) -> None:
        settings = get_settings()
        self.model_path = Path(settings.ML_MODEL_DIR) / "opportunity_model.joblib"
        self.meta_path = Path(settings.ML_MODEL_DIR) / "opportunity_metadata.json"
        self._model: Any = None
        self._metadata: Dict[str, Any] = {}
        if self.model_path.exists() and self.meta_path.exists():
            try:
                self._model = joblib.load(self.model_path)
                self._metadata = json.loads(self.meta_path.read_text(encoding="utf-8"))
            except Exception:
                self._model = None

    def predict(
        self,
        *,
        stage: str,
        estimated_value: float,
        engagement_count: int,
        interaction_count: int,
        purchase_intent: str,
        lead_age_days: int,
        days_since_last_contact: int,
        lead_score_value: float,
    ) -> Dict[str, Any]:
        stage_key = (stage or "discovery").lower()
        if stage_key == "converted":
            return {
                "conversion_probability": 1.0,
                "prediction_method": "closed_outcome",
                "risk_classification": "low",
                "is_stalled": False,
                "pipeline_weighted_value": round(estimated_value, 2),
                "follow_up_priority": "low",
                "recommended_next_actions": ["Archive onboarding checklist and schedule quarterly review."],
                "risk_factors": [],
            }
        if stage_key == "lost":
            return {
                "conversion_probability": 0.0,
                "prediction_method": "closed_outcome",
                "risk_classification": "critical",
                "is_stalled": False,
                "pipeline_weighted_value": 0.0,
                "follow_up_priority": "low",
                "recommended_next_actions": ["Document competitive/pricing loss reason for quarterly analytics."],
                "risk_factors": ["Opportunity marked lost."],
            }

        is_stalled = days_since_last_contact >= 14 or (lead_age_days >= 21 and interaction_count <= 1)
        risk_factors: List[str] = []
        if days_since_last_contact >= 14:
            risk_factors.append(f"No contact logged for {days_since_last_contact} days (stalled threshold: 14d).")
        if interaction_count <= 1 and lead_age_days >= 10:
            risk_factors.append("Low interaction velocity relative to lead age.")
        if (purchase_intent or "").lower() in {"low", "unknown"}:
            risk_factors.append("Purchase intent not yet validated with procurement stakeholder.")

        # Use trained ML model only when available and trained on >= threshold labeled rows
        settings = get_settings()
        if self._model is not None and int(self._metadata.get("training_samples", 0)) >= settings.ML_MIN_LABELED_SAMPLES:
            import pandas as pd

            features = pd.DataFrame(
                [
                    {
                        "stage": stage_key,
                        "estimated_value": estimated_value,
                        "engagement_count": engagement_count,
                        "interaction_count": interaction_count,
                        "purchase_intent": (purchase_intent or "medium").lower(),
                        "lead_age_days": lead_age_days,
                        "days_since_last_contact": days_since_last_contact,
                        "lead_score": lead_score_value,
                    }
                ]
            )
            prob = float(np.clip(self._model.predict_proba(features)[0][1], 0.02, 0.98))
            method = f"trained_ml_model ({self._metadata.get('model_version', 'v1')})"
        else:
            # Transparent heuristic estimate (never disguised as ML)
            base = STAGE_BASE_PROBABILITY.get(stage_key, 0.25)
            intent_adj = {"urgent": 0.14, "high": 0.10, "medium": 0.02, "low": -0.08, "unknown": -0.10}.get(
                (purchase_intent or "medium").lower(), 0.0
            )
            score_adj = ((lead_score_value - 50.0) / 100.0) * 0.18
            velocity_adj = 0.06 if interaction_count >= 3 else 0.0
            stall_penalty = -0.18 if is_stalled else 0.0
            prob = float(np.clip(base + intent_adj + score_adj + velocity_adj + stall_penalty, 0.05, 0.95))
            method = "heuristic_estimate"

        if is_stalled or prob < 0.30:
            risk = "high" if prob >= 0.20 else "critical"
            priority = "high"
        elif prob < 0.55:
            risk = "medium"
            priority = "medium"
        else:
            risk = "low"
            priority = "medium" if stage_key in {"proposal", "negotiation"} else "low"

        next_actions: List[str] = []
        if is_stalled:
            next_actions.append("Trigger manager-reviewed reactivation follow-up within 24 hours.")
        if stage_key == "discovery":
            next_actions.append("Confirm therapeutic committee / formulary decision makers and clinical trial dossier needs.")
        elif stage_key == "evaluation":
            next_actions.append("Share approved scientific product monograph and arrange medical science liaison briefing.")
        elif stage_key in {"proposal", "negotiation"}:
            next_actions.append("Validate volume tier pricing and cold-chain SLA delivery schedule.")

        return {
            "conversion_probability": round(prob, 4),
            "prediction_method": method,
            "risk_classification": risk,
            "is_stalled": is_stalled,
            "pipeline_weighted_value": round(estimated_value * prob, 2),
            "follow_up_priority": priority,
            "recommended_next_actions": next_actions,
            "risk_factors": risk_factors,
        }
