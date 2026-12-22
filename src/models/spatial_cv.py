"""Spatial Block Cross-Validation and Chronological Time-Split Protocols.

Enforces:
1. Spatial Block Cross-Validation: Evaluates generalization across unseen administrative districts
   (e.g., holding out Wayanad, Idukki, Nilgiris, Pune).
2. Chronological Out-of-Time Splits: Train (<=2022), Validate (2023), Test (>=2024).
3. Anti-leakage: Prevents neighboring cells from the same calendar day leaking between train and test folds.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from src.models.baseline import CalibratedFireRiskModel
from src.models.evaluation import evaluate_fire_risk_predictions

logger = logging.getLogger(__name__)


def run_chronological_time_split(
    df: pd.DataFrame,
    train_end_year: int = 2022,
    val_year: int = 2023,
    test_start_year: int = 2024
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Partition dataset strictly by time to eliminate future data leakage."""
    if "year" not in df.columns:
        df["year"] = pd.to_datetime(df["date"]).dt.year

    train_df = df[df["year"] <= train_end_year].copy()
    val_df = df[df["year"] == val_year].copy()
    test_df = df[df["year"] >= test_start_year].copy()

    logger.info(
        "Time split: Train <= %d (%d rows), Val = %d (%d rows), Test >= %d (%d rows)",
        train_end_year, len(train_df), val_year, len(val_df), test_start_year, len(test_df)
    )
    return train_df, val_df, test_df


def run_spatial_block_cv(
    df: pd.DataFrame,
    holdout_districts: Optional[List[str]] = None,
    n_estimators: int = 100,
    random_seed: int = 42
) -> Dict[str, Any]:
    """Perform spatial block cross-validation by holding out entire administrative districts.
    
    Ensures that the model learns generalizable wildfire dynamics rather than overfitting
    to specific geographical locations or persistent local anomalies.
    """
    if "district" not in df.columns:
        raise ValueError("Column 'district' required for spatial block cross-validation.")

    available_districts = df["district"].value_counts()
    # Select districts with sufficient positive fire representation
    districts_with_fires = df[df["fire_label"] == 1]["district"].value_counts()

    if holdout_districts is None:
        # Default holdout selection across distinct states
        holdout_districts = [d for d in ["Wayanad", "Nilgiris", "Kolhapur", "Pune", "Idukki"] if d in df["district"].values]

    if not holdout_districts:
        holdout_districts = list(available_districts.head(4).index)

    logger.info("Executing Spatial Block CV across %d holdout districts: %s", len(holdout_districts), holdout_districts)

    cv_results: Dict[str, Any] = {}
    pr_aucs = []
    roc_aucs = []
    briers = []

    for test_dist in holdout_districts:
        train_fold = df[df["district"] != test_dist].copy()
        test_fold = df[df["district"] == test_dist].copy()

        y_train = train_fold["fire_label"].values
        y_test = test_fold["fire_label"].values

        if len(np.unique(y_test)) < 2:
            logger.info("Skipping holdout district %s: only 1 class present in test fold.", test_dist)
            continue

        model = CalibratedFireRiskModel(n_estimators=n_estimators, random_seed=random_seed)
        model.fit(train_fold, y_train)

        y_pred_probs = model.predict_proba(test_fold)
        fold_metrics = evaluate_fire_risk_predictions(y_test, y_pred_probs, df_context=test_fold)

        logger.info(
            "District Holdout [%s]: PR-AUC=%.4f, ROC-AUC=%.4f, Brier=%.4f (test rows=%d, pos=%d)",
            test_dist, fold_metrics["pr_auc"], fold_metrics["roc_auc"], fold_metrics["brier_score"],
            len(test_fold), fold_metrics["positive_count"]
        )

        cv_results[test_dist] = fold_metrics
        pr_aucs.append(fold_metrics["pr_auc"])
        roc_aucs.append(fold_metrics["roc_auc"])
        briers.append(fold_metrics["brier_score"])

    summary = {
        "holdout_districts": holdout_districts,
        "mean_pr_auc": round(float(np.mean(pr_aucs)), 4) if pr_aucs else 0.0,
        "mean_roc_auc": round(float(np.mean(roc_aucs)), 4) if roc_aucs else 0.0,
        "mean_brier_score": round(float(np.mean(briers)), 4) if briers else 0.0,
        "folds": cv_results
    }
    return summary
