"""Train and evaluate Lead Conversion & Opportunity Conversion models on holdout splits.

Usage:
    python -m app.ml.training.train_models --dataset datasets/synthetic_pharma_leads.csv
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from app.ml.evaluation.evaluate import evaluate_binary_classifier

LEAD_CATEGORICAL = ["organization_type", "therapeutic_area", "purchase_intent", "city"]
LEAD_NUMERIC = ["estimated_annual_value", "engagement_count", "interaction_count", "data_completeness"]

OPP_CATEGORICAL = ["stage", "purchase_intent"]
OPP_NUMERIC = [
    "estimated_value",
    "engagement_count",
    "interaction_count",
    "lead_age_days",
    "days_since_last_contact",
    "lead_score",
]


def _build_preprocessor(cat_cols: list[str], num_cols: list[str]) -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            (
                "cat",
                Pipeline(
                    [
                        ("impute", SimpleImputer(strategy="constant", fill_value="Unknown")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                cat_cols,
            ),
            (
                "num",
                Pipeline(
                    [
                        ("impute", SimpleImputer(strategy="median")),
                        ("scale", StandardScaler()),
                    ]
                ),
                num_cols,
            ),
        ]
    )


def train_and_evaluate(dataset_path: Path, output_dir: Path) -> dict:
    df = pd.read_csv(dataset_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Lead Conversion Model (XGBoost vs RandomForest baseline)
    X_lead = df[LEAD_CATEGORICAL + LEAD_NUMERIC]
    y_lead = df["converted"].astype(int).to_numpy()

    X_train, X_test, y_train, y_test = train_test_split(
        X_lead, y_lead, test_size=0.25, random_state=42, stratify=y_lead
    )

    xgb_pipe = Pipeline(
        [
            ("prep", _build_preprocessor(LEAD_CATEGORICAL, LEAD_NUMERIC)),
            (
                "clf",
                XGBClassifier(
                    n_estimators=120,
                    max_depth=4,
                    learning_rate=0.08,
                    subsample=0.85,
                    colsample_bytree=0.85,
                    random_state=42,
                    eval_metric="logloss",
                ),
            ),
        ]
    )
    xgb_pipe.fit(X_train, y_train)
    lead_proba = xgb_pipe.predict_proba(X_test)[:, 1]
    lead_pred = (lead_proba >= 0.5).astype(int)
    lead_metrics = evaluate_binary_classifier(y_test, lead_pred, lead_proba)

    # Extract top feature importances from XGBoost
    feature_names = xgb_pipe.named_steps["prep"].get_feature_names_out()
    importances = xgb_pipe.named_steps["clf"].feature_importances_
    top_idx = np.argsort(importances)[::-1][:6]
    top_importances = {str(feature_names[i]): round(float(importances[i]), 4) for i in top_idx}

    joblib.dump(xgb_pipe, output_dir / "lead_scoring_model.joblib")
    lead_meta = {
        "model_version": "xgb-lead-v1",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "training_samples": int(len(X_train)),
        "holdout_samples": int(len(X_test)),
        "holdout_metrics": lead_metrics,
        "top_feature_importances": top_importances,
    }
    (output_dir / "lead_scoring_metadata.json").write_text(
        json.dumps(lead_meta, indent=2), encoding="utf-8"
    )

    # 2. Opportunity Conversion Model (RandomForest on stage + engagement + recency)
    X_opp = df[OPP_CATEGORICAL + OPP_NUMERIC]
    y_opp = df["converted"].astype(int).to_numpy()
    Xo_tr, Xo_te, yo_tr, yo_te = train_test_split(
        X_opp, y_opp, test_size=0.25, random_state=42, stratify=y_opp
    )
    opp_pipe = Pipeline(
        [
            ("prep", _build_preprocessor(OPP_CATEGORICAL, OPP_NUMERIC)),
            ("clf", RandomForestClassifier(n_estimators=150, max_depth=6, random_state=42)),
        ]
    )
    opp_pipe.fit(Xo_tr, yo_tr)
    opp_proba = opp_pipe.predict_proba(Xo_te)[:, 1]
    opp_pred = (opp_proba >= 0.5).astype(int)
    opp_metrics = evaluate_binary_classifier(yo_te, opp_pred, opp_proba)

    joblib.dump(opp_pipe, output_dir / "opportunity_model.joblib")
    opp_meta = {
        "model_version": "rf-opportunity-v1",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "training_samples": int(len(Xo_tr)),
        "holdout_samples": int(len(Xo_te)),
        "holdout_metrics": opp_metrics,
    }
    (output_dir / "opportunity_metadata.json").write_text(
        json.dumps(opp_meta, indent=2), encoding="utf-8"
    )

    return {"lead_model": lead_meta, "opportunity_model": opp_meta}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=Path("datasets/synthetic_pharma_leads.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("app/ml/models"))
    args = parser.parse_args()
    summary = train_and_evaluate(args.dataset, args.output_dir)
    print(json.dumps(summary, indent=2))
