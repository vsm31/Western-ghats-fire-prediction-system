"""Script: build_grid.py

CLI entrypoint to extract the Western Ghats boundary from Google Earth Engine (or override),
generate the equal-area regular 1 km grid, and save local Parquet and GeoJSON caches.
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

# Configure logging
LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "build_grid.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("build_grid")


def update_manifest(region_id: str, boundary_path: str, grid_path: str, cell_count: int, resolution: int):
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
    manifest["datasets"]["boundary"] = {
        "region_id": region_id,
        "path": boundary_path,
        "updated_at": datetime.datetime.now().isoformat()
    }
    manifest["datasets"]["grid"] = {
        "region_id": region_id,
        "path": grid_path,
        "resolution_meters": resolution,
        "cell_count": cell_count,
        "updated_at": datetime.datetime.now().isoformat()
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    logger.info("Updated data/MANIFEST.json successfully.")


def main():
    parser = argparse.ArgumentParser(description="Build Western Ghats boundary polygon and 1km metric grid.")
    parser.add_argument("--region", type=str, default="western_ghats", help="Region ID config to load")
    parser.add_argument("--resolution", type=int, default=None, help="Grid resolution in meters (default from config: 1000m)")
    parser.add_argument("--force", action="store_true", help="Force recomputation ignoring cache")
    args = parser.parse_args()

    logger.info("Starting grid generation pipeline for region: %s", args.region)
    config = load_region_config(args.region)

    # 1. Fetch boundary
    logger.info("Step 1: Fetching and verifying region boundary polygon...")
    boundary_gdf = get_region_boundary(config, force_refresh=args.force)
    logger.info("Boundary geometry loaded: %d feature(s), bounds: %s", len(boundary_gdf), boundary_gdf.total_bounds)

    # 2. Build grid
    resolution = args.resolution or config.grid.resolution_meters
    logger.info("Step 2: Generating metric grid at %d meters resolution...", resolution)
    grid_gdf = get_or_build_grid(
        region_config=config,
        boundary_gdf=boundary_gdf,
        force_refresh=args.force,
        subsample_resolution_meters=args.resolution
    )

    cell_count = len(grid_gdf)
    logger.info("Grid build complete. Total valid cells inside boundary: %d", cell_count)
    logger.info("Sample districts distribution:\n%s", grid_gdf["district"].value_counts().head(10).to_string())

    # 3. Update manifest
    update_manifest(
        region_id=config.id,
        boundary_path=config.boundary.local_cache_path,
        grid_path=config.boundary.grid_cache_path if not args.resolution else f"data/interim/{config.id}_grid_{resolution}m.parquet",
        cell_count=cell_count,
        resolution=resolution
    )
    logger.info("SUCCESS: Phase 1 boundary & grid assets built.")


if __name__ == "__main__":
    main()
