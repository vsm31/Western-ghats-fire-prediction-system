"""Regular metric grid generator and spatial partitioner for fire risk modeling.

Generates a 1 km x 1 km (or user-configurable) regular grid in an equal-area projection
(EPSG:32643 UTM Zone 43N), strictly clipped to the Western Ghats polygon boundary.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Tuple, Dict
import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box, Point, Polygon
from shapely.ops import unary_union

from src.config import RegionSettings

logger = logging.getLogger(__name__)


# Approximate bounding coordinates for priority districts within the Western Ghats corridor
# Used for initial spatial labeling when detailed district shapefiles are unavailable.
PRIORITY_DISTRICT_BOUNDS = [
    # Gujarat
    {"state": "Gujarat", "district": "Valsad", "lat_range": (20.2, 20.8), "lon_range": (72.7, 73.5)},
    {"state": "Gujarat", "district": "Dang", "lat_range": (20.6, 21.1), "lon_range": (73.4, 74.0)},
    # Maharashtra
    {"state": "Maharashtra", "district": "Nashik", "lat_range": (19.5, 20.6), "lon_range": (73.3, 74.3)},
    {"state": "Maharashtra", "district": "Pune", "lat_range": (18.2, 19.3), "lon_range": (73.2, 74.2)},
    {"state": "Maharashtra", "district": "Satara", "lat_range": (17.3, 18.2), "lon_range": (73.5, 74.5)},
    {"state": "Maharashtra", "district": "Kolhapur", "lat_range": (15.7, 17.2), "lon_range": (73.6, 74.5)},
    # Goa
    {"state": "Goa", "district": "North Goa", "lat_range": (15.4, 15.8), "lon_range": (73.7, 74.3)},
    {"state": "Goa", "district": "South Goa", "lat_range": (14.9, 15.4), "lon_range": (73.8, 74.4)},
    # Karnataka
    {"state": "Karnataka", "district": "Belgaum", "lat_range": (15.3, 16.5), "lon_range": (74.0, 75.0)},
    {"state": "Karnataka", "district": "Uttara Kannada", "lat_range": (14.2, 15.4), "lon_range": (74.1, 75.2)},
    {"state": "Karnataka", "district": "Shimoga", "lat_range": (13.6, 14.6), "lon_range": (74.6, 75.8)},
    {"state": "Karnataka", "district": "Chikmagalur", "lat_range": (12.9, 13.9), "lon_range": (75.0, 76.2)},
    {"state": "Karnataka", "district": "Kodagu", "lat_range": (11.9, 12.8), "lon_range": (75.4, 76.2)},
    # Kerala
    {"state": "Kerala", "district": "Kannur", "lat_range": (11.7, 12.3), "lon_range": (75.2, 75.9)},
    {"state": "Kerala", "district": "Wayanad", "lat_range": (11.4, 12.0), "lon_range": (75.8, 76.5)},
    {"state": "Kerala", "district": "Palakkad", "lat_range": (10.4, 11.2), "lon_range": (76.2, 76.9)},
    {"state": "Kerala", "district": "Idukki", "lat_range": (9.5, 10.3), "lon_range": (76.7, 77.4)},
    # Tamil Nadu
    {"state": "Tamil Nadu", "district": "Nilgiris", "lat_range": (11.2, 11.7), "lon_range": (76.4, 77.0)},
    {"state": "Tamil Nadu", "district": "Coimbatore", "lat_range": (10.7, 11.3), "lon_range": (76.8, 77.2)},
    {"state": "Tamil Nadu", "district": "Theni", "lat_range": (9.6, 10.2), "lon_range": (77.1, 77.6)},
]


def assign_district_and_state(lat: float, lon: float) -> Tuple[str, str]:
    """Deterministically assign a cell centroid to its exact Western Ghats administrative district and state."""
    try:
        from src.data.spatial_lookup import resolve_location
        res = resolve_location(lat, lon, allow_network=False)
        return res["district"], res["state"]
    except Exception as e:
        logger.warning("Spatial lookup fallback for (%f, %f): %s", lat, lon, e)
        # Bounding fallback
        for item in PRIORITY_DISTRICT_BOUNDS:
            lat_min, lat_max = item["lat_range"]
            lon_min, lon_max = item["lon_range"]
            if lat_min <= lat <= lat_max and lon_min <= lon <= lon_max:
                return item["district"], item["state"]
        if lat >= 19.3:
            return "Thane", "Maharashtra"
        elif lat >= 18.2:
            return "Pune", "Maharashtra"
        elif lat >= 17.2:
            return "Satara", "Maharashtra"
        elif lat >= 15.7:
            return "Kolhapur", "Maharashtra"
        elif lat >= 14.5:
            return "Uttara Kannada", "Karnataka"
        elif lat >= 13.0:
            return "Shimoga", "Karnataka"
        elif lat >= 11.5:
            return "Wayanad", "Kerala"
        else:
            return "Idukki", "Kerala"


def generate_grid_cells(
    boundary_gdf: gpd.GeoDataFrame,
    resolution_meters: int = 1000,
    projected_crs: str = "EPSG:32643",
    cell_prefix: str = "WG"
) -> gpd.GeoDataFrame:
    """Generate a regular fishnet grid clipped to the region boundary in equal-area projection."""
    logger.info("Projecting boundary to %s for equal-area grid creation", projected_crs)
    b_proj = boundary_gdf.to_crs(projected_crs)
    boundary_union = b_proj.unary_union

    xmin, ymin, xmax, ymax = boundary_union.bounds
    logger.info("Projected bounds (meters): x=[%.1f, %.1f], y=[%.1f, %.1f]", xmin, xmax, ymin, ymax)

    x_coords = np.arange(xmin, xmax, resolution_meters)
    y_coords = np.arange(ymin, ymax, resolution_meters)
    logger.info("Grid dimensions: %d columns x %d rows", len(x_coords), len(y_coords))

    grid_boxes = []
    for x in x_coords:
        for y in y_coords:
            grid_boxes.append(box(x, y, x + resolution_meters, y + resolution_meters))

    raw_grid = gpd.GeoDataFrame({"geometry": grid_boxes}, crs=projected_crs)
    
    # Retain cells whose centroids are strictly within the Western Ghats boundary polygon
    logger.info("Filtering %d candidate grid cells by centroid containment against boundary...", len(raw_grid))
    raw_centroids = raw_grid.geometry.centroid
    inside_mask = raw_centroids.within(boundary_union)
    clipped_grid = raw_grid[inside_mask].copy()
    logger.info("Retained %d cells with centroids strictly inside boundary.", len(clipped_grid))

    # Compute centroids in projected coordinates
    proj_centroids = clipped_grid.geometry.centroid
    clipped_grid["centroid_x"] = proj_centroids.x
    clipped_grid["centroid_y"] = proj_centroids.y
    wgs84_centroids = proj_centroids.to_crs("EPSG:4326")
    
    # Transform grid polygon back to EPSG:4326 for GeoJSON export
    grid_wgs84 = clipped_grid.to_crs("EPSG:4326")
    grid_wgs84["longitude"] = wgs84_centroids.x
    grid_wgs84["latitude"] = wgs84_centroids.y

    # Assign deterministic cell ID
    grid_wgs84 = grid_wgs84.sort_values(by=["latitude", "longitude"], ascending=[False, True]).reset_index(drop=True)
    grid_wgs84["cell_id"] = [f"{cell_prefix}_{i:06d}" for i in range(len(grid_wgs84))]

    # Assign administrative district and state
    districts_states = [assign_district_and_state(lat, lon) for lat, lon in zip(grid_wgs84["latitude"], grid_wgs84["longitude"])]
    grid_wgs84["district"] = [ds[0] for ds in districts_states]
    grid_wgs84["state"] = [ds[1] for ds in districts_states]
    grid_wgs84["area_km2"] = (resolution_meters / 1000.0) ** 2

    return grid_wgs84


def get_or_build_grid(
    region_config: RegionSettings,
    boundary_gdf: Optional[gpd.GeoDataFrame] = None,
    force_refresh: bool = False,
    subsample_resolution_meters: Optional[int] = None
) -> gpd.GeoDataFrame:
    """Retrieve the cached grid or build it if not present."""
    res = subsample_resolution_meters or region_config.grid.resolution_meters
    parquet_path = Path(region_config.boundary.grid_cache_path)
    
    # If custom subsample resolution is requested, use unique path
    if subsample_resolution_meters and subsample_resolution_meters != region_config.grid.resolution_meters:
        parquet_path = parquet_path.parent / f"{parquet_path.stem}_{res}m.parquet"

    if parquet_path.exists() and not force_refresh:
        logger.info("Loading cached grid from %s", parquet_path)
        return gpd.read_parquet(parquet_path)

    from src.data.boundaries import get_region_boundary
    if boundary_gdf is None:
        boundary_gdf = get_region_boundary(region_config)

    grid_gdf = generate_grid_cells(
        boundary_gdf=boundary_gdf,
        resolution_meters=res,
        projected_crs=region_config.crs_projected,
        cell_prefix=region_config.grid.cell_prefix
    )

    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    grid_gdf.to_parquet(parquet_path)
    logger.info("Saved grid parquet to %s (%d cells)", parquet_path, len(grid_gdf))

    # Also export GeoJSON cache for dashboard and fast API queries
    geojson_path = Path(region_config.boundary.grid_geojson_cache_path)
    if not subsample_resolution_meters:
        if len(grid_gdf) <= 15000:
            grid_gdf.to_file(geojson_path, driver="GeoJSON")
            logger.info("Saved grid GeoJSON to %s", geojson_path)
        else:
            # For 100k+ cells, save centroid points as GeoJSON for instant web rendering
            centroids_gdf = gpd.GeoDataFrame(
                grid_gdf[["cell_id", "latitude", "longitude", "district", "state", "area_km2"]],
                geometry=[Point(xy) for xy in zip(grid_gdf["longitude"], grid_gdf["latitude"])],
                crs="EPSG:4326"
            )
            centroids_gdf.to_file(geojson_path, driver="GeoJSON")
            logger.info("Saved lightweight centroid GeoJSON to %s (%d points)", geojson_path, len(centroids_gdf))

    return grid_gdf
