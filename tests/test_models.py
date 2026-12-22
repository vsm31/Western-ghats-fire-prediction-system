"""Unit and integration tests for calibrated fire risk models, SHAP explainability, and registry."""

import numpy as np
import pandas as pd
import pytest
from src.features.pipeline import FEATURE_COLUMNS
from src.models.baseline import CalibratedFireRiskModel
from src.models.evaluation import evaluate_fire_risk_predictions
from src.models.registry import save_fire_risk_model, load_fire_risk_model


@pytest.fixture
def synthetic_training_data():
    """Generate synthetic dataset with realistic feature values."""
    np.random.seed(42)
    n = 200
    data = {}
    for col in FEATURE_COLUMNS:
        data[col] = np.random.uniform(0.1, 10.0, size=n)

    df = pd.DataFrame(data)
    df["cell_id"] = [f"WG_SYN_{i:04d}" for i in range(n)]
    df["district"] = np.random.choice(["Wayanad", "Nilgiris", "Pune", "Kolhapur"], size=n)
    df["state"] = np.random.choice(["Kerala", "Tamil Nadu", "Maharashtra"], size=n)
    df["date"] = pd.date_range("2024-03-01", periods=n, freq="D")
    df["fire_label"] = np.random.choice([0, 1], size=n, p=[0.85, 0.15])
    return df


def test_model_training_and_calibration(synthetic_training_data):
    """Verify model fits, returns calibrated probabilities in [0, 1], and produces SHAP explanations."""
    df = synthetic_training_data
    model = CalibratedFireRiskModel(n_estimators=30, random_seed=42)
    model.fit(df, df["fire_label"].values)

    probs = model.predict_proba(df)
    assert len(probs) == len(df)
    assert (probs >= 0.0).all() and (probs <= 1.0).all(), "Predicted risks must be valid probabilities [0, 1]"

    # Test point explanation
    explanation = model.explain_prediction(df.iloc[[0]], top_k=3)
    assert len(explanation) == 3
    assert "feature" in explanation[0]
    assert "importance" in explanation[0]


def test_evaluation_metrics_computation(synthetic_training_data):
    """Verify evaluation metric calculations."""
    df = synthetic_training_data
    y_true = df["fire_label"].values
    y_prob = np.random.uniform(0.0, 1.0, size=len(y_true))

    metrics = evaluate_fire_risk_predictions(y_true, y_prob, df_context=df)
    assert "pr_auc" in metrics
    assert "roc_auc" in metrics
    assert "brier_score" in metrics
    assert "threshold_metrics" in metrics
    assert "medium" in metrics["threshold_metrics"]


def test_model_registry_save_load(tmp_path, synthetic_training_data):
    """Verify model serialization and deserialization with metadata."""
    df = synthetic_training_data
    model = CalibratedFireRiskModel(n_estimators=20, random_seed=42)
    model.fit(df, df["fire_label"].values)

    dummy_metrics = {"pr_auc": 0.85, "roc_auc": 0.92, "brier_score": 0.02}
    saved_dir = save_fire_risk_model(
        model=model,
        metrics=dummy_metrics,
        region_id="test_region",
        training_date_range=("2024-03-01", "2024-03-10"),
        version_tag="test_v1",
        models_dir=tmp_path
    )

    loaded_model, meta = load_fire_risk_model("test_v1", models_dir=tmp_path)
    assert meta["model_version"] == "test_v1"
    assert meta["evaluation_metrics"]["pr_auc"] == 0.85

    # Verify predictions match perfectly
    orig_pred = model.predict_proba(df)
    loaded_pred = loaded_model.predict_proba(df)
    assert np.allclose(orig_pred, loaded_pred)
