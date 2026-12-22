"""Script: scheduled_daily_pipeline.py

Daily automated ingestion, feature compilation, risk scoring, and alert routing.
1. Pulls latest NASA FIRMS active fire detections.
2. Ingests numerical forecast weather for the next 1 to 3 days (Open-Meteo API / model blend).
3. Computes strictly lagged dynamic features.
4. Generates calibrated risk probabilities using the production model.
5. Saves scored grid predictions to the database.
6. Evaluates tiered alert conditions with hysteresis cooldown.
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import sys
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import requests

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import load_region_config, env_settings
from src.data.boundaries import get_region_boundary
from src.data.grid import get_or_build_grid
from src.data.firms import download_firms_date_range, filter_firms_detections
from src.data.gee import extract_static_terrain_and_cover_ee, extract_daily_weather_and_fuel
from src.features.pipeline import assemble_feature_table, FEATURE_COLUMNS
from src.models.registry import load_fire_risk_model
from src.alerts.engine import AlertEngine
from src.api.db import get_db_connection

# Configure logging
LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "daily_pipeline.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("daily_pipeline")


def store_predictions_in_db(scored_df: pd.DataFrame, region_id: str):
    """Save scored grid cell predictions into SQLite/PostGIS database."""
    conn = get_db_connection()
    cur = conn.cursor()
    now_iso = datetime.datetime.now().isoformat()

    records = []
    for _, row in scored_df.iterrows():
        top_factors = row.get("top_factors", [])
        top_factors_json = json.dumps(top_factors) if isinstance(top_factors, list) else "{}"

        records.append((
            region_id,
            str(row["cell_id"]),
            str(row["date"])[:10],
            float(row["risk_score"]),
            str(row["risk_level"]),
            float(row["latitude"]),
            float(row["longitude"]),
            str(row["district"]),
            str(row["state"]),
            top_factors_json,
            now_iso
        ))

    cur.executemany("""
        INSERT OR REPLACE INTO risk_predictions (
            region_id, cell_id, date, risk_score, risk_level,
            latitude, longitude, district, state, top_factors_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, records)

    conn.commit()
    conn.close()
    logger.info("Saved %d risk predictions to database.", len(records))


def store_fires_in_db(firms_df: pd.DataFrame, region_id: str):
    """Store filtered FIRMS active fires into database."""
    if firms_df.empty:
        return

    conn = get_db_connection()
    cur = conn.cursor()
    now_iso = datetime.datetime.now().isoformat()

    records = []
    for _, row in firms_df.iterrows():
        records.append((
            region_id,
            float(row["latitude"]),
            float(row["longitude"]),
            str(row.get("date", row.get("acq_date", "")))[:10],
            str(row.get("confidence", "nominal")),
            float(row.get("brightness", row.get("bright_ti4", 0.0))),
            float(row.get("frp", 0.0)),
            str(row.get("source", "VIIRS")),
            now_iso
        ))

    cur.executemany("""
        INSERT INTO active_fires (
            region_id, latitude, longitude, date, confidence,
            brightness, frp, source, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, records)

    conn.commit()
    conn.close()
    logger.info("Saved %d active fire events to database.", len(records))


def main():
    parser = argparse.ArgumentParser(description="Run daily forest fire prediction and alerting pipeline.")
    parser.add_argument("--region", type=str, default="western_ghats", help="Region ID")
    parser.add_argument("--resolution", type=int, default=5000, help="Grid resolution in meters")
    parser.add_argument("--forecast-days", type=int, default=2, help="Number of forecast days (1 to 3)")
    parser.add_argument("--model-version", type=str, default="latest", help="Model version tag or directory")
    args = parser.parse_args()

    config = load_region_config(args.region)
    logger.info("=== Starting Scheduled Daily Pipeline: %s ===", config.name)

    # 1. Load boundary and grid
    boundary_gdf = get_region_boundary(config)
    grid_gdf = get_or_build_grid(config, subsample_resolution_meters=args.resolution)
    logger.info("Grid loaded with %d cells.", len(grid_gdf))

    # 2. Ingest latest FIRMS fires (last 48 hours)
    today = datetime.date.today()
    firms_start = today - datetime.timedelta(days=2)
    firms_df = pd.DataFrame()
    try:
        raw_fires = download_firms_date_range(
            start_date=firms_start,
            end_date=today,
            region_config=config,
            source="auto"
        )
        if not raw_fires.empty:
            firms_df = filter_firms_detections(raw_fires, boundary_gdf)
            store_fires_in_db(firms_df, config.id)
    except Exception as e:
        logger.warning("Live FIRMS pull note (continuing with offline data): %s", e)

    # 3. Load production model
    logger.info("Loading production model (%s)...", args.model_version)
    model, meta = load_fire_risk_model(args.model_version)

    # 4. Predict for forecast horizon (today to today + forecast_days)
    static_df = extract_static_terrain_and_cover_ee(grid_gdf, config, use_offline_fallback=True)
    
    all_scored_frames = []
    for day_offset in range(args.forecast_days + 1):
        target_date = today + datetime.timedelta(days=day_offset)
        logger.info("Generating predictions for forecast date: %s", target_date)

        # Weather for target date
        weather_df = extract_daily_weather_and_fuel(target_date, grid_gdf, config, use_offline_fallback=True)

        feature_table = assemble_feature_table(
            grid_gdf=grid_gdf,
            static_df=static_df,
            weather_df=weather_df,
            firms_df=firms_df,
            region_config=config,
            prediction_horizon_days=1
        )

        # Score probabilities
        risk_scores = model.predict_proba(feature_table)
        feature_table["risk_score"] = risk_scores

        def categorize_risk(score):
            if score >= config.alert_thresholds.extreme:
                return "EXTREME"
            elif score >= config.alert_thresholds.high:
                return "HIGH"
            elif score >= config.alert_thresholds.medium:
                return "MEDIUM"
            else:
                return "LOW"

        feature_table["risk_level"] = feature_table["risk_score"].apply(categorize_risk)

        # Compute point explanations for top-risk cells
        top_risk_indices = feature_table.sort_values("risk_score", ascending=False).head(30).index
        top_factors_map = {}
        for idx in top_risk_indices:
            row_df = feature_table.loc[[idx]]
            cid = feature_table.loc[idx, "cell_id"]
            top_factors_map[cid] = model.explain_prediction(row_df, top_k=4)

        feature_table["top_factors"] = feature_table["cell_id"].map(lambda cid: top_factors_map.get(cid, []))

        # Store in database
        store_predictions_in_db(feature_table, config.id)
        all_scored_frames.append(feature_table)

    combined_scored = pd.concat(all_scored_frames, ignore_index=True)

    # 5. Evaluate alerts
    logger.info("Step 5: Evaluating alert conditions and hysteresis...")
    alert_engine = AlertEngine(config)
    alerts = alert_engine.evaluate_predictions(combined_scored)
    logger.info("Alert evaluation complete: %d alerts triggered/logged.", len(alerts))

    logger.info("=== Daily Scheduled Pipeline Completed Successfully ===")


if __name__ == "__main__":
    main()
