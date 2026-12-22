"""Reclassify districts and states in the grid parquets and database to high accuracy.

This script updates:
1. data/interim/western_ghats_grid.parquet (125k cells)
2. data/interim/western_ghats_grid_5000m.parquet (5.4k cells)
3. data/fire_system.db (risk_predictions table)
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sqlite3
import time
import geopandas as gpd
from src.data.spatial_lookup import DISTRICT_NAME_CORRECTIONS


def reclassify_grid_gdf(grid_path: Path, districts_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    print(f"Reading {grid_path}...")
    grid = gpd.read_parquet(grid_path)
    points = gpd.GeoDataFrame(
        grid[["cell_id", "latitude", "longitude"]],
        geometry=gpd.points_from_xy(grid.longitude, grid.latitude),
        crs="EPSG:4326"
    )

    print("Executing polygon spatial join...")
    joined = gpd.sjoin(points, districts_gdf[["district", "state", "geometry"]], how="left", predicate="within")
    joined = joined[~joined.index.duplicated(keep="first")]

    na_mask = joined["district"].isna()
    if na_mask.any():
        print(f"Resolving {na_mask.sum()} fringe cells...")
        for idx in joined[na_mask].index:
            pt = points.loc[idx].geometry
            nearest = districts_gdf.distance(pt).idxmin()
            joined.loc[idx, "district"] = districts_gdf.loc[nearest, "district"]
            joined.loc[idx, "state"] = districts_gdf.loc[nearest, "state"]

    grid["district"] = joined["district"].replace(DISTRICT_NAME_CORRECTIONS).values
    grid["state"] = joined["state"].values
    return grid


def main():
    districts_path = Path("data/interim/districts_wg.parquet")
    if not districts_path.exists():
        raise FileNotFoundError("data/interim/districts_wg.parquet not found!")

    districts = gpd.read_parquet(districts_path)

    # 1. Update 5000m grid
    p5k = Path("data/interim/western_ghats_grid_5000m.parquet")
    if p5k.exists():
        grid5k = reclassify_grid_gdf(p5k, districts)
        grid5k.to_parquet(p5k)
        print(f"Successfully re-saved {p5k} with {len(grid5k)} accurately labeled cells.")

    # 2. Update 1km grid
    p1k = Path("data/interim/western_ghats_grid.parquet")
    if p1k.exists():
        grid1k = reclassify_grid_gdf(p1k, districts)
        grid1k.to_parquet(p1k)
        print(f"Successfully re-saved {p1k} with {len(grid1k)} accurately labeled cells.")

    # 3. Update SQLite database risk_predictions table
    db_path = Path("data/fire_system.db")
    if db_path.exists() and p5k.exists():
        print("Updating SQLite database risk_predictions...")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()

        # Build mapping from 5000m grid or 1km grid
        cell_map = {}
        for _, row in grid5k.iterrows():
            cell_map[str(row["cell_id"])] = (str(row["district"]), str(row["state"]))

        # Also add any 1k cells if present
        for _, row in grid1k.iterrows():
            if str(row["cell_id"]) not in cell_map:
                cell_map[str(row["cell_id"])] = (str(row["district"]), str(row["state"]))

        # Batch update risk_predictions
        updates = [(dist, st, cid) for cid, (dist, st) in cell_map.items()]
        cur.executemany("""
            UPDATE risk_predictions
            SET district = ?, state = ?
            WHERE cell_id = ?
        """, updates)
        conn.commit()
        print(f"Updated {cur.rowcount} records in risk_predictions.")

        # Print district breakdown in database
        cur.execute("SELECT district, count(*) FROM risk_predictions GROUP BY district ORDER BY count(*) DESC LIMIT 15")
        rows = cur.fetchall()
        print("Updated database district breakdown:")
        for r in rows:
            print(f"  {r[0]}: {r[1]}")
        conn.close()

    print("Reclassification complete!")


if __name__ == "__main__":
    main()
