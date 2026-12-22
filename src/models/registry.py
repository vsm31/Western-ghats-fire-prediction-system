"""Model Registry and Artifact Storage for Versioned Fire Risk Models.

Saves and loads calibrated models, metadata JSON (training dates, region config hash, metrics),
feature names, and updates data/MANIFEST.json.
"""

from __future__ import annotations

import datetime
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
import joblib

logger = logging.getLogger(__name__)

DEFAULT_MODELS_DIR = Path("models")


def save_fire_risk_model(
    model: Any,
    metrics: Dict[str, Any],
    region_id: str,
    training_date_range: Tuple[str, str],
    version_tag: Optional[str] = None,
    models_dir: Path = DEFAULT_MODELS_DIR
) -> Path:
    """Save model binary and JSON metadata."""
    models_dir.mkdir(parents=True, exist_ok=True)
    if version_tag is None:
        version_tag = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    model_dir = models_dir / f"model_{region_id}_{version_tag}"
    model_dir.mkdir(parents=True, exist_ok=True)

    # 1. Save model binary
    model_path = model_dir / "model.joblib"
    joblib.dump(model, model_path)
    logger.info("Saved model artifact to %s", model_path)

    # 2. Save metadata JSON
    metadata = {
        "model_version": version_tag,
        "region_id": region_id,
        "model_type": getattr(model, "model_type", "lightgbm"),
        "calibration_method": getattr(model, "calibration_method", "isotonic"),
        "training_start": training_date_range[0],
        "training_end": training_date_range[1],
        "feature_names": getattr(model, "feature_names", []),
        "evaluation_metrics": metrics,
        "saved_at": datetime.datetime.now().isoformat()
    }

    meta_path = model_dir / "metadata.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, default=str)

    # 3. Create or update 'latest' pointer symlink or directory copy
    latest_dir = models_dir / "latest"
    latest_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, latest_dir / "model.joblib")
    with open(latest_dir / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, default=str)

    # 4. Update data/MANIFEST.json
    manifest_path = Path("data/MANIFEST.json")
    if manifest_path.exists():
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
            manifest.setdefault("models", {})
            manifest["models"][f"{region_id}_{version_tag}"] = {
                "path": str(model_dir),
                "metrics": {
                    "pr_auc": metrics.get("pr_auc"),
                    "roc_auc": metrics.get("roc_auc"),
                    "brier_score": metrics.get("brier_score")
                },
                "updated_at": datetime.datetime.now().isoformat()
            }
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2)
            logger.info("Updated data/MANIFEST.json with model metadata.")
        except Exception as e:
            logger.warning("Could not update manifest: %s", e)

    return model_dir


def load_fire_risk_model(
    model_identifier: str = "latest",
    models_dir: Path = DEFAULT_MODELS_DIR
) -> Tuple[Any, Dict[str, Any]]:
    """Load model artifact and metadata JSON by version tag or directory name."""
    if (models_dir / model_identifier).exists():
        target_dir = models_dir / model_identifier
    else:
        candidates = list(models_dir.glob(f"*{model_identifier}*"))
        if not candidates:
            raise FileNotFoundError(f"Model '{model_identifier}' not found in {models_dir}")
        target_dir = sorted(candidates)[-1]

    model_file = target_dir / "model.joblib"
    meta_file = target_dir / "metadata.json"

    if not model_file.exists():
        raise FileNotFoundError(f"Missing model.joblib in {target_dir}")

    model = joblib.load(model_file)
    meta = {}
    if meta_file.exists():
        with open(meta_file, "r", encoding="utf-8") as f:
            meta = json.load(f)

    logger.info("Successfully loaded model from %s", target_dir)
    return model, meta
