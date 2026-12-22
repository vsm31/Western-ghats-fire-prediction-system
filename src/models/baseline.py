"""Baseline Fire Risk Gradient Boosting Model with Probability Calibration and SHAP Explainability.

Implements:
- LightGBM / XGBoost binary classifier with cost-sensitive rare event weighting
- Probability calibration via Isotonic Regression / Platt Scaling
- SHAP TreeExplainer for feature importance and local point explanations
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple, Union
import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
from sklearn.calibration import CalibratedClassifierCV
from sklearn.base import BaseEstimator

from src.features.pipeline import FEATURE_COLUMNS

logger = logging.getLogger(__name__)


class CalibratedFireRiskModel:
    """End-to-end calibrated fire risk classification model."""

    def __init__(
        self,
        model_type: str = "lightgbm",
        n_estimators: int = 150,
        learning_rate: float = 0.05,
        max_depth: int = 6,
        subsample: float = 0.8,
        colsample_bytree: float = 0.8,
        calibration_method: str = "isotonic",
        random_seed: int = 42
    ):
        self.model_type = model_type
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.subsample = subsample
        self.colsample_bytree = colsample_bytree
        self.calibration_method = calibration_method
        self.random_seed = random_seed

        self.feature_names = list(FEATURE_COLUMNS)
        self.base_estimator: Optional[BaseEstimator] = None
        self.calibrated_model: Optional[CalibratedClassifierCV] = None
        self.explainer: Optional[shap.TreeExplainer] = None

    def fit(
        self,
        X_train: pd.DataFrame,
        y_train: np.ndarray,
        X_val: Optional[pd.DataFrame] = None,
        y_val: Optional[np.ndarray] = None
    ) -> CalibratedFireRiskModel:
        """Fit base gradient booster and calibrate probabilities on validation data."""
        # Align features
        X_tr = X_train[self.feature_names].copy().fillna(0.0)
        y_tr = np.asarray(y_train).astype(int)

        pos_count = int(y_tr.sum())
        neg_count = len(y_tr) - pos_count
        scale_pos_weight = max(1.0, float(neg_count / max(1, pos_count)))
        logger.info(
            "Training %s on %d samples (pos=%d, neg=%d, scale_pos_weight=%.2f)...",
            self.model_type, len(y_tr), pos_count, neg_count, scale_pos_weight
        )

        if self.model_type == "lightgbm":
            self.base_estimator = lgb.LGBMClassifier(
                n_estimators=self.n_estimators,
                learning_rate=self.learning_rate,
                max_depth=self.max_depth,
                subsample=self.subsample,
                colsample_bytree=self.colsample_bytree,
                scale_pos_weight=scale_pos_weight,
                random_state=self.random_seed,
                verbose=-1
            )
        else:
            import xgboost as xgb
            self.base_estimator = xgb.XGBClassifier(
                n_estimators=self.n_estimators,
                learning_rate=self.learning_rate,
                max_depth=self.max_depth,
                subsample=self.subsample,
                colsample_bytree=self.colsample_bytree,
                scale_pos_weight=scale_pos_weight,
                random_state=self.random_seed,
                eval_metric="logloss"
            )

        # Fit base estimator
        self.base_estimator.fit(X_tr, y_tr)

        # Fit CalibratedClassifierCV
        # If separate validation set provided, calibrate on val set; otherwise use 3-fold CV
        logger.info("Calibrating model probabilities using %s method...", self.calibration_method)
        if X_val is not None and y_val is not None and len(np.unique(y_val)) > 1:
            X_v = X_val[self.feature_names].copy().fillna(0.0)
            self.calibrated_model = CalibratedClassifierCV(
                estimator=self.base_estimator,
                method=self.calibration_method,
                cv="prefit"
            )
            self.calibrated_model.fit(X_v, y_val)
        else:
            self.calibrated_model = CalibratedClassifierCV(
                estimator=self.base_estimator,
                method=self.calibration_method,
                cv=3
            )
            self.calibrated_model.fit(X_tr, y_tr)

        # Initialize SHAP TreeExplainer on base estimator
        try:
            self.explainer = shap.TreeExplainer(self.base_estimator)
            logger.info("SHAP TreeExplainer initialized successfully.")
        except Exception as e:
            logger.warning("SHAP TreeExplainer init note: %s", e)
            self.explainer = None

        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        """Predict calibrated fire risk probabilities in [0.0, 1.0]."""
        if self.calibrated_model is None:
            raise RuntimeError("Model has not been trained yet. Call fit() first.")
        X_mat = X[self.feature_names].copy().fillna(0.0)
        probs = self.calibrated_model.predict_proba(X_mat)[:, 1]
        return probs

    def predict_risk(self, X: pd.DataFrame) -> np.ndarray:
        """Alias for predict_proba."""
        return self.predict_proba(X)

    def explain_prediction(
        self,
        row_df: pd.DataFrame,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Explain the fire risk prediction for a single row using SHAP contributions."""
        X_single = row_df[self.feature_names].iloc[[0]].fillna(0.0)
        
        if self.explainer is not None:
            shap_values = self.explainer.shap_values(X_single)
            # In binary classification, shap_values can be a list or array
            if isinstance(shap_values, list):
                vals = shap_values[1][0]
            elif len(shap_values.shape) == 2:
                vals = shap_values[0]
            else:
                vals = shap_values[0, :, 1]
        else:
            # Fallback to feature importance weights
            importances = getattr(self.base_estimator, "feature_importances_", np.ones(len(self.feature_names)))
            vals = importances / importances.sum()

        contributions = []
        for feat, val, raw_val in zip(self.feature_names, vals, X_single.iloc[0]):
            contributions.append({
                "feature": feat,
                "importance": float(val),
                "feature_value": float(raw_val) if isinstance(raw_val, (int, float, np.number)) else str(raw_val)
            })

        # Sort descending by absolute SHAP contribution
        contributions.sort(key=lambda x: abs(x["importance"]), reverse=True)
        return contributions[:top_k]

    def get_global_feature_importances(self) -> pd.DataFrame:
        """Return global feature importances sorted descending."""
        if hasattr(self.base_estimator, "feature_importances_"):
            imp = self.base_estimator.feature_importances_
        else:
            imp = np.zeros(len(self.feature_names))

        df = pd.DataFrame({
            "feature": self.feature_names,
            "importance": imp
        }).sort_values("importance", ascending=False).reset_index(drop=True)
        return df
