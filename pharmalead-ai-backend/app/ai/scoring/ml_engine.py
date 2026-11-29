import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import joblib
import numpy as np

from app.core.config import get_settings


class LeadConversionMLPredictor:
    """Loads a trained scikit-learn / XGBoost pipeline when sufficient labeled data exists.

    Never presents a rule-based fallback as an ML prediction.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self.model_dir = Path(settings.ML_MODEL_DIR)
        self.model_path = self.model_dir / "lead_scoring_model.joblib"
        self.meta_path = self.model_dir / "lead_scoring_metadata.json"
        self._model: Any = None
        self._metadata: Dict[str, Any] = {}
        self._load_if_available()

    def _load_if_available(self) -> None:
        if self.model_path.exists() and self.meta_path.exists():
            try:
                self._model = joblib.load(self.model_path)
                self._metadata = json.loads(self.meta_path.read_text(encoding="utf-8"))
            except Exception:
                self._model = None
                self._metadata = {}

    @property
    def is_ready(self) -> bool:
        settings = get_settings()
        n_samples = int(self._metadata.get("training_samples", 0))
        return self._model is not None and n_samples >= settings.ML_MIN_LABELED_SAMPLES

    @property
    def model_version(self) -> Optional[str]:
        return self._metadata.get("model_version") if self.is_ready else None

    def predict_conversion_probability(
        self, feature_row: Dict[str, Any]
    ) -> Tuple[Optional[float], Optional[Dict[str, float]]]:
        if not self.is_ready:
            return None, None

        import pandas as pd

        df = pd.DataFrame([feature_row])
        proba = float(self._model.predict_proba(df)[0][1])

        # Compute local feature contribution summary if linear/tree importances exist
        importances: Dict[str, float] = self._metadata.get("top_feature_importances", {})
        return round(float(np.clip(proba, 0.0, 1.0)), 4), importances
