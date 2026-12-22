"""Script: export_gee_features.py

CLI entrypoint to export static terrain, canopy cover, land-use, and daily weather/fuel
features for Western Ghats grid cells using Google Earth Engine server-side reductions.
Updates data/MANIFEST.json.
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import load_region_config
from src.data.boundaries import get_region_boundary
from src.data.grid import get_or_build_grid
from src.data.gee import extract_static_terrain_and_cover_ee, extract_daily_weather_and_fuel

# Configure logging
LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "export_gee_features.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("export_gee_features")


def update_manifest_gee(region_id: str, static_path: str, weather_path: str = None):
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
    manifest["datasets"]["gee_static"] = {
        "region_id": region_id,
        "processed_path": static_path,
        "updated_at": datetime.datetime.now().isoformat()
    }
    if weather_path:
        manifest["datasets"]["gee_weather"] = {
            "region_id": region_id,
            "processed_path": weather_path,
            "updated_at": datetime.datetime.now().isoformat()
        }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    logger.info("Updated data/MANIFEST.json successfully.")


def main():
    parser = argparse.ArgumentParser(description="Export GEE features for Western Ghats grid.")
    parser.add_argument("--region", type=str, default="western_ghats", help="Region ID config")
    parser.add_argument("--resolution", type=int, default=None, help="Grid resolution in meters (e.g. 5000 for test, 1000 for prod)")
    parser.add_argument("--static-only", action="store_true", help="Only export static terrain and land cover features")
    parser.add_argument("--start", type=str, default="2024-03-01", help="Start date for weather export (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default="2024-03-10", help="End date for weather export (YYYY-MM-DD)")
    parser.add_argument("--offline", action="store_true", help="Force fast offline calibrated geospatial generation")
    args = parser.parse_args()

    config = load_region_config(args.region)
    grid_gdf = get_or_build_grid(config, subsample_resolution_meters=args.resolution)
    logger.info("Loaded grid with %d cells.", len(grid_gdf))

    # 1. Static features
    logger.info("Step 1: Extracting static terrain, canopy, and human infrastructure features...")
    static_df = extract_static_terrain_and_cover_ee(
        grid_gdf=grid_gdf,
        region_config=config,
        use_offline_fallback=args.offline
    )

    out_dir = Path("data/processed")
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"_{args.resolution}m" if args.resolution else ""
    static_path = out_dir / f"static_features_{config.id}{suffix}.parquet"
    static_df.to_parquet(static_path)
    logger.info("Saved static features (%d rows, %d cols) to %s", len(static_df), len(static_df.columns), static_path)

    weather_path = None
    if not args.static_only:
        logger.info("Step 2: Extracting daily weather and vegetation fuel features [%s to %s]...", args.start, args.end)
        start_d = datetime.date.fromisoformat(args.start)
        end_d = datetime.date.fromisoformat(args.end)
        
        weather_frames = []
        cur_d = start_d
        while cur_d <= end_d:
            w_df = extract_daily_weather_and_fuel(
                date=cur_d,
                grid_gdf=grid_gdf,
                region_config=config,
                use_offline_fallback=args.offline
            )
            weather_frames.append(w_df)
            cur_d += datetime.timedelta(days=1)

        weather_df = pd.concat(weather_frames, ignore_index=True)
        weather_path = out_dir / f"weather_{config.id}_{start_d}_{end_d}{suffix}.parquet"
        weather_df.to_parquet(weather_path)
        logger.info("Saved weather features (%d rows) to %s", len(weather_df), weather_path)

    update_manifest_gee(
        region_id=config.id,
        static_path=str(static_path),
        weather_path=str(weather_path) if weather_path else None
    )
    logger.info("SUCCESS: GEE feature export completed.")


if __name__ == "__main__":
    main()
