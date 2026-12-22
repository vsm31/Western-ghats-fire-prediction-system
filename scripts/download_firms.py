"""Script: download_firms.py

CLI entrypoint to download NASA FIRMS active fire data via Area API in resumable chunks,
apply confidence, polygon containment, and static anomaly filters, and update data/MANIFEST.json.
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
from src.data.firms import download_firms_date_range, filter_firms_detections

# Configure logging
LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "download_firms.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("download_firms")


def update_manifest_firms(region_id: str, out_path: str, record_count: int, start_date: str, end_date: str, source: str):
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
    manifest["datasets"]["firms"] = {
        "region_id": region_id,
        "source": source,
        "start_date": start_date,
        "end_date": end_date,
        "filtered_record_count": record_count,
        "processed_path": out_path,
        "updated_at": datetime.datetime.now().isoformat()
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    logger.info("Updated data/MANIFEST.json with FIRMS dataset info.")


def main():
    parser = argparse.ArgumentParser(description="Download and filter NASA FIRMS active fire detections.")
    parser.add_argument("--region", type=str, default="western_ghats", help="Region ID config")
    parser.add_argument("--start", type=str, default="2024-03-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default="2024-03-10", help="End date (YYYY-MM-DD)")
    parser.add_argument("--source", type=str, default="auto", help="FIRMS sensor source ('auto', 'VIIRS_SNPP_SP', 'VIIRS_SNPP_NRT', 'MODIS_SP')")
    parser.add_argument("--chunk-days", type=int, default=5, help="Days per API request chunk (max 5)")
    parser.add_argument("--force", action="store_true", help="Force re-download cached chunks")
    args = parser.parse_args()

    config = load_region_config(args.region)
    start_d = datetime.date.fromisoformat(args.start)
    end_d = datetime.date.fromisoformat(args.end)

    logger.info("Step 1: Loading Western Ghats boundary polygon...")
    boundary_gdf = get_region_boundary(config)

    logger.info("Step 2: Downloading FIRMS data from %s to %s (source: %s)...", start_d, end_d, args.source)
    raw_df = download_firms_date_range(
        start_date=start_d,
        end_date=end_d,
        region_config=config,
        source=args.source,
        chunk_days=args.chunk_days,
        force_refresh=args.force
    )

    if raw_df.empty:
        logger.warning("No FIRMS detections retrieved. Writing empty placeholder dataset.")
        filtered_df = raw_df
    else:
        logger.info("Step 3: Applying quality, confidence, and polygon containment filters...")
        filtered_df = filter_firms_detections(
            df=raw_df,
            boundary_gdf=boundary_gdf,
            remove_static_anomalies=True
        )

    out_dir = Path("data/processed")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"firms_{config.id}_{args.source}_{start_d}_{end_d}.parquet"
    filtered_df.to_parquet(out_path)
    logger.info("Saved %d filtered FIRMS detections to %s", len(filtered_df), out_path)

    update_manifest_firms(
        region_id=config.id,
        out_path=str(out_path),
        record_count=len(filtered_df),
        start_date=str(start_d),
        end_date=str(end_d),
        source=args.source
    )
    logger.info("SUCCESS: FIRMS download and processing complete.")


if __name__ == "__main__":
    main()
