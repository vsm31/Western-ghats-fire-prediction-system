"""Script: build_feature_table.py

CLI tool to compile the unified cell-by-date feature table with labels,
stored as Parquet partitioned by year under data/processed/feature_table/.
Updates data/MANIFEST.json.
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import sys
from pathlib import Path
import geopandas as gpd
import pandas as pd

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import load_region_config
from src.data.grid import get_or_build_grid
from src.data.gee import extract_static_terrain_and_cover_ee, extract_daily_weather_and_fuel
from src.features.pipeline import assemble_feature_table, sample_stratified_training_data, FEATURE_COLUMNS

# Configure logging
LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "build_feature_table.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("build_feature_table")


def update_manifest_feature_table(region_id: str, out_dir: str, row_count: int, pos_count: int, years: list):
    manifest_path = Path("data/MANIFEST.json")
    manifest = {}
    if manifest_path.exists():
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception:
            manifest = {}

    manifest.setdefault("datasets", {})
    manifest["updated_at"] = datetime.datetime.now().isoformat()
    manifest["datasets"]["feature_table"] = {
        "region_id": region_id,
        "path": out_dir,
        "total_rows": row_count,
        "positive_labels": pos_count,
        "years": years,
        "feature_columns": FEATURE_COLUMNS,
        "updated_at": datetime.datetime.now().isoformat()
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    logger.info("Updated data/MANIFEST.json successfully.")


def main():
    parser = argparse.ArgumentParser(description="Build unified cell-by-date feature table with labels.")
    parser.add_argument("--region", type=str, default="western_ghats", help="Region ID")
    parser.add_argument("--resolution", type=int, default=5000, help="Grid resolution in meters (default 5000 for rapid iteration, 1000 for full resolution)")
    parser.add_argument("--start", type=str, default="2024-03-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default="2024-03-10", help="End date (YYYY-MM-DD)")
    parser.add_argument("--horizon", type=int, default=1, help="Prediction horizon in days")
    parser.add_argument("--sample-ratio", type=int, default=10, help="Negative to positive sampling ratio for training set (0 to keep all)")
    args = parser.parse_args()

    config = load_region_config(args.region)
    logger.info("Building feature table for %s [%s to %s] at %dm resolution...", config.id, args.start, args.end, args.resolution)

    # 1. Grid
    grid_gdf = get_or_build_grid(config, subsample_resolution_meters=args.resolution)
    logger.info("Grid loaded: %d cells.", len(grid_gdf))

    # 2. Static features
    static_df = extract_static_terrain_and_cover_ee(grid_gdf, config, use_offline_fallback=True)

    # 3. Weather features
    start_d = datetime.date.fromisoformat(args.start)
    end_d = datetime.date.fromisoformat(args.end)
    cur_d = start_d
    weather_frames = []
    logger.info("Generating daily weather and fuel dynamics [%s to %s]...", start_d, end_d)
    while cur_d <= end_d:
        w_df = extract_daily_weather_and_fuel(cur_d, grid_gdf, config, use_offline_fallback=True)
        weather_frames.append(w_df)
        cur_d += datetime.timedelta(days=1)
    weather_df = pd.concat(weather_frames, ignore_index=True)

    # 4. FIRMS active fire labels
    firms_files = list(Path("data/processed").glob("firms_*.parquet"))
    firms_df = pd.DataFrame()
    if firms_files:
        best_f = max(firms_files, key=lambda f: f.stat().st_size)
        logger.info("Loading active fire detections from: %s", best_f)
        firms_df = pd.read_parquet(best_f)

    # 5. Assemble table
    feature_table = assemble_feature_table(
        grid_gdf=grid_gdf,
        static_df=static_df,
        weather_df=weather_df,
        firms_df=firms_df,
        region_config=config,
        prediction_horizon_days=args.horizon
    )

    # 6. Save partitioned by year
    out_base = Path("data/processed/feature_table")
    out_base.mkdir(parents=True, exist_ok=True)
    
    years = sorted(feature_table["year"].unique())
    for yr in years:
        yr_df = feature_table[feature_table["year"] == yr].copy()
        yr_dir = out_base / f"year={yr}"
        yr_dir.mkdir(parents=True, exist_ok=True)
        yr_path = yr_dir / f"features_{args.resolution}m.parquet"
        yr_df.to_parquet(yr_path, index=False)
        logger.info("Saved %d rows for year=%d to %s", len(yr_df), yr, yr_path)

    # If sampling requested, create a training sample parquet
    if args.sample_ratio > 0 and feature_table["fire_label"].sum() > 0:
        sampled_train_df = sample_stratified_training_data(feature_table, neg_to_pos_ratio=args.sample_ratio)
        sample_path = out_base / f"train_sampled_{args.resolution}m.parquet"
        sampled_train_df.to_parquet(sample_path, index=False)
        logger.info("Saved stratified training set (%d rows) to %s", len(sampled_train_df), sample_path)

    pos_labels = int(feature_table["fire_label"].sum())
    update_manifest_feature_table(
        region_id=config.id,
        out_dir=str(out_base),
        row_count=len(feature_table),
        pos_count=pos_labels,
        years=[int(y) for y in years]
    )

    logger.info("SUCCESS: Feature table assembled (%d total rows, %d positive fire events).", len(feature_table), pos_labels)


if __name__ == "__main__":
    main()
