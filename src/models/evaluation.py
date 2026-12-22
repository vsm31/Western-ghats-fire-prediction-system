"""Comprehensive evaluation metrics for rare-event forest fire risk prediction.

Calculates:
- PR-AUC (Primary metric due to extreme class rarity)
- ROC-AUC
- Brier Score (measure of calibrated probability accuracy)
- Recall at fixed precision thresholds
- Precision & Recall at alert thresholds (Medium 0.40, High 0.65, Extreme 0.85)
- Fire-season-only evaluation vs full-year evaluation
- State-by-state performance breakdown
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    precision_recall_curve,
    roc_auc_score,
    precision_score,
    recall_score,
    f1_score,
)

logger = logging.getLogger(__name__)


def compute_recall_at_fixed_precision(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    target_precision: float = 0.70
) -> float:
    """Calculate the maximum recall achievable at or above a target precision level."""
    precisions, recalls, _ = precision_recall_curve(y_true, y_prob)
    valid_recalls = recalls[precisions >= target_precision]
    return float(np.max(valid_recalls)) if len(valid_recalls) > 0 else 0.0


def evaluate_fire_risk_predictions(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    df_context: Optional[pd.DataFrame] = None,
    thresholds: Optional[Dict[str, float]] = None
) -> Dict[str, Any]:
    """Compute all evaluation metrics across overall, fire-season, and state slices."""
    if thresholds is None:
        thresholds = {"medium": 0.40, "high": 0.65, "extreme": 0.85}

    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob).astype(float)

    total_samples = len(y_true)
    positive_count = int(y_true.sum())
    pos_rate = (positive_count / total_samples) * 100.0 if total_samples > 0 else 0.0

    # Handle edge case where no positive fires exist in test slice
    if positive_count == 0 or positive_count == total_samples:
        logger.warning("Single class slice encountered (positives=%d/%d). Returning basic metrics.", positive_count, total_samples)
        return {
            "total_samples": total_samples,
            "positive_count": positive_count,
            "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4)
        }

    # Core Discrimination & Calibration Metrics
    pr_auc = float(average_precision_score(y_true, y_prob))
    roc_auc = float(roc_auc_score(y_true, y_prob))
    brier = float(brier_score_loss(y_true, y_prob))
    recall_at_70_prec = compute_recall_at_fixed_precision(y_true, y_prob, target_precision=0.70)

    # Threshold-specific Operational Metrics
    threshold_metrics = {}
    for level, thresh in thresholds.items():
        y_pred = (y_prob >= thresh).astype(int)
        p = float(precision_score(y_true, y_pred, zero_division=0))
        r = float(recall_score(y_true, y_pred, zero_division=0))
        f1 = float(f1_score(y_true, y_pred, zero_division=0))
        alert_count = int(y_pred.sum())
        threshold_metrics[level] = {
            "threshold": thresh,
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
            "alert_count": alert_count,
            "alert_rate_pct": round((alert_count / total_samples) * 100.0, 3)
        }

    # Reliability calibration curve
    prob_true, prob_pred = calibration_curve(y_true, y_prob, n_bins=5, strategy="uniform")
    calibration_data = {
        "bin_pred_probs": [round(float(p), 4) for p in prob_pred],
        "bin_true_probs": [round(float(p), 4) for p in prob_true]
    }

    results: Dict[str, Any] = {
        "total_samples": total_samples,
        "positive_count": positive_count,
        "positive_rate_pct": round(pos_rate, 4),
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "brier_score": round(brier, 4),
        "recall_at_70_precision": round(recall_at_70_prec, 4),
        "threshold_metrics": threshold_metrics,
        "calibration": calibration_data
    }

    # Sub-slice analysis: Fire Season vs Off-Season
    if df_context is not None:
        df_ctx = df_context.reset_index(drop=True)
        if "is_fire_season" in df_ctx.columns:
            fs_mask = df_ctx["is_fire_season"].values.astype(bool)
            if fs_mask.sum() > 0 and y_true[fs_mask].sum() > 0:
                results["fire_season_metrics"] = {
                    "pr_auc": round(float(average_precision_score(y_true[fs_mask], y_prob[fs_mask])), 4),
                    "roc_auc": round(float(roc_auc_score(y_true[fs_mask], y_prob[fs_mask])), 4),
                    "brier_score": round(float(brier_score_loss(y_true[fs_mask], y_prob[fs_mask])), 4),
                    "samples": int(fs_mask.sum()),
                    "positives": int(y_true[fs_mask].sum())
                }

        # Sub-slice analysis: Per-State Breakdown
        if "state" in df_ctx.columns:
            state_breakdown = {}
            for state_name, state_grp in df_ctx.groupby("state"):
                idx = state_grp.index.values
                y_t_state = y_true[idx]
                y_p_state = y_prob[idx]
                
                if len(np.unique(y_t_state)) > 1:
                    state_breakdown[state_name] = {
                        "pr_auc": round(float(average_precision_score(y_t_state, y_p_state)), 4),
                        "roc_auc": round(float(roc_auc_score(y_t_state, y_p_state)), 4),
                        "positives": int(y_t_state.sum()),
                        "total": len(y_t_state)
                    }
            results["state_metrics"] = state_breakdown

    return results
