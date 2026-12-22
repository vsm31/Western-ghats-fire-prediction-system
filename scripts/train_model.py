"""Script: train_model.py

Model training, probability calibration, spatial block cross-validation, and SHAP explainability.
Saves model artifacts to models/ and updates data/MANIFEST.json.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")  # Non-interactive backend
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import load_region_config
from src.features.pipeline import FEATURE_COLUMNS, sample_stratified_training_data
from src.models.baseline import CalibratedFireRiskModel
from src.models.evaluation import evaluate_fire_risk_predictions
from src.models.spatial_cv import run_spatial_block_cv
from src.models.registry import save_fire_risk_model

# Configure logging
LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "train_model.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("train_model")


def plot_feature_importances(model: CalibratedFireRiskModel, out_path: Path):
    """Generate and save global feature importance chart."""
    df_imp = model.get_global_feature_importances().head(15)
    plt.figure(figsize=(10, 6))
    plt.barh(df_imp["feature"][::-1], df_imp["importance"][::-1], color="#e65100")
    plt.xlabel("Importance / Split Gain")
    plt.title("Western Ghats Forest Fire Risk - Top 15 Feature Importances")
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=150)
    plt.close()
    logger.info("Saved feature importance figure to %s", out_path)


def main():
    parser = argparse.ArgumentParser(description="Train calibrated fire risk prediction model.")
    parser.add_argument("--region", type=str, default="western_ghats", help="Region ID")
    parser.add_argument("--resolution", type=int, default=5000, help="Grid resolution in meters")
    parser.add_argument("--model-type", type=str, default="lightgbm", choices=["lightgbm", "xgboost"])
    parser.add_argument("--calibration", type=str, default="isotonic", choices=["isotonic", "sigmoid"])
    parser.add_argument("--spatial-cv", action="store_true", help="Run spatial block cross-validation across holdout districts")
    args = parser.parse_args()

    config = load_region_config(args.region)
    logger.info("Starting model training for %s (%s, calibration=%s)...", config.id, args.model_type, args.calibration)

    # 1. Load feature table
    feat_files = list(Path("data/processed/feature_table").glob(f"**/features_{args.resolution}m.parquet"))
    if not feat_files:
        # Fallback to any feature parquet
        feat_files = list(Path("data/processed/feature_table").glob("**/*.parquet"))
    if not feat_files:
        raise FileNotFoundError("No feature table found. Run scripts/build_feature_table.py first.")

    full_df = pd.concat([pd.read_parquet(f) for f in feat_files], ignore_index=True).drop_duplicates()
    logger.info("Loaded feature table with %d rows (%d positive fires).", len(full_df), int(full_df["fire_label"].sum()))

    # 2. Spatial Block Cross-Validation (if requested)
    spatial_cv_summary = None
    if args.spatial_cv:
        logger.info("Running Spatial Block Cross-Validation across Western Ghats districts...")
        spatial_cv_summary = run_spatial_block_cv(full_df, n_estimators=80)
        logger.info(
            "Spatial Block CV Summary: Mean PR-AUC=%.4f, Mean ROC-AUC=%.4f, Mean Brier=%.4f",
            spatial_cv_summary["mean_pr_auc"], spatial_cv_summary["mean_roc_auc"], spatial_cv_summary["mean_brier_score"]
        )

    # 3. Train-Test Split (Hold out 20% chronologically or by spatial split)
    full_df = full_df.sort_values("date").reset_index(drop=True)
    split_idx = int(len(full_df) * 0.8)
    train_raw = full_df.iloc[:split_idx].copy()
    test_df = full_df.iloc[split_idx:].copy()

    # Stratified sampling for training set efficiency (1:10 ratio)
    train_df = sample_stratified_training_data(train_raw, neg_to_pos_ratio=10)
    logger.info("Final Train set: %d rows (sampled). Test set: %d rows (natural distribution).", len(train_df), len(test_df))

    # 4. Train model with calibration
    model = CalibratedFireRiskModel(
        model_type=args.model_type,
        n_estimators=120,
        calibration_method=args.calibration,
        random_seed=42
    )
    model.fit(
        X_train=train_df,
        y_train=train_df["fire_label"].values,
        X_val=test_df,
        y_val=test_df["fire_label"].values
    )

    # 5. Evaluate on Test Set (evaluated on the natural, unsampled distribution)
    logger.info("Evaluating calibrated predictions on test set (natural distribution)...")
    y_test_true = test_df["fire_label"].values
    y_test_prob = model.predict_proba(test_df)

    eval_metrics = evaluate_fire_risk_predictions(
        y_true=y_test_true,
        y_prob=y_test_prob,
        df_context=test_df,
        thresholds=config.alert_thresholds.model_dump()
    )

    logger.info("=== Model Performance on Test Set ===")
    logger.info("PR-AUC (Primary):          %.4f", eval_metrics.get("pr_auc", 0.0))
    logger.info("ROC-AUC:                   %.4f", eval_metrics.get("roc_auc", 0.0))
    logger.info("Brier Score:               %.4f", eval_metrics.get("brier_score", 0.0))
    logger.info("Recall at 70%% Precision:   %.4f", eval_metrics.get("recall_at_70_precision", 0.0))
    if "threshold_metrics" in eval_metrics:
        for lvl, tm in eval_metrics["threshold_metrics"].items():
            if isinstance(tm, dict):
                logger.info("Threshold [%s >= %.2f]: Precision=%.4f, Recall=%.4f, Alerts=%d", lvl, tm["threshold"], tm["precision"], tm["recall"], tm["alert_count"])

    # 6. Save SHAP / Feature Importance Plot
    reports_dir = Path("reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    plot_feature_importances(model, reports_dir / "feature_importance.png")

    # 7. Save model artifact in registry
    date_min = str(full_df["date"].min())[:10]
    date_max = str(full_df["date"].max())[:10]
    if spatial_cv_summary:
        eval_metrics["spatial_block_cv"] = spatial_cv_summary

    saved_dir = save_fire_risk_model(
        model=model,
        metrics=eval_metrics,
        region_id=config.id,
        training_date_range=(date_min, date_max)
    )
    logger.info("SUCCESS: Trained model saved to %s", saved_dir)


if __name__ == "__main__":
    main()
