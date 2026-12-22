"""Boundary extraction, polygon caching, and spatial containment filtering.

Extracts the Western Ghats polygon from RESOLVE Ecoregions 2017 via Google Earth Engine,
supports custom GeoJSON/Shapefile overrides, and enforces strict spatial containment.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional, Union, List
import geopandas as gpd
from shapely.geometry import shape, Point, MultiPolygon, Polygon
from shapely.ops import unary_union
import ee

from src.config import RegionSettings, env_settings

logger = logging.getLogger(__name__)


_EE_INITIALIZED = False

def init_earth_engine(project_id: Optional[str] = None) -> bool:
    """Initialize the Google Earth Engine Python client."""
    global _EE_INITIALIZED
    if _EE_INITIALIZED:
        return True
    proj = project_id or env_settings.ee_project_id
    try:
        if proj:
            ee.Initialize(project=proj)
        else:
            ee.Initialize()
        _EE_INITIALIZED = True
        logger.info("Earth Engine initialized successfully (project=%s)", proj)
        return True
    except Exception as e:
        logger.warning("Earth Engine initialization failed or unauthenticated: %s", e)
        return False


def verify_and_fetch_ecoregions_ee(
    ee_asset: str,
    ecoregion_field: str,
    ecoregion_names: List[str]
) -> gpd.GeoDataFrame:
    """Query Earth Engine for the specified ecoregions.
    
    CRITICAL REQUIREMENT: Fails loudly if any listed ecoregion returns 0 features.
    """
    init_earth_engine()

    fc = ee.FeatureCollection(ee_asset)
    features_list = []

    for name in ecoregion_names:
        sub_fc = fc.filter(ee.Filter.eq(ecoregion_field, name))
        count = sub_fc.size().getInfo()
        if count == 0:
            raise ValueError(
                f"Ecoregion verification FAILED: '{name}' not found in dataset '{ee_asset}' (count=0)."
            )
        logger.info("Verified ecoregion '%s' (features found: %d)", name, count)
        
        # Download geometry for this ecoregion
        geojson_data = sub_fc.getInfo()
        gdf = gpd.GeoDataFrame.from_features(geojson_data, crs="EPSG:4326")
        gdf["selected_ecoregion"] = name
        features_list.append(gdf)

    combined_gdf = gpd.GeoDataFrame(
        gpd.pd.concat(features_list, ignore_index=True),
        crs="EPSG:4326"
    )
    return combined_gdf


def get_region_boundary(
    region_config: RegionSettings,
    force_refresh: bool = False
) -> gpd.GeoDataFrame:
    """Retrieve the boundary polygon for a region, using local cache, user override, or Earth Engine.
    
    Returns a GeoDataFrame with a single dissolved geometry in EPSG:4326.
    """
    cache_path = Path(region_config.boundary.local_cache_path)
    
    # 1. User-supplied override polygon if specified
    override_path = region_config.boundary.polygon_override_path
    if override_path and Path(override_path).exists():
        logger.info("Loading user-supplied boundary override: %s", override_path)
        gdf = gpd.read_file(override_path)
        if gdf.crs != region_config.crs_geographic:
            gdf = gdf.to_crs(region_config.crs_geographic)
        dissolved = gpd.GeoDataFrame(geometry=[unary_union(gdf.geometry)], crs=region_config.crs_geographic)
        dissolved["region_id"] = region_config.id
        return dissolved

    # 2. Check local cached file
    if cache_path.exists() and not force_refresh:
        logger.info("Loading cached boundary polygon from %s", cache_path)
        gdf = gpd.read_file(cache_path)
        if gdf.crs != region_config.crs_geographic:
            gdf = gdf.to_crs(region_config.crs_geographic)
        return gdf

    # 3. Query Earth Engine
    logger.info("Fetching ecoregions from Earth Engine asset: %s", region_config.boundary.ee_asset)
    raw_gdf = verify_and_fetch_ecoregions_ee(
        ee_asset=region_config.boundary.ee_asset,
        ecoregion_field=region_config.boundary.ecoregion_field,
        ecoregion_names=region_config.boundary.ecoregions
    )

    # Dissolve all matching ecoregions into a single boundary polygon
    dissolved_geom = unary_union(raw_gdf.geometry)
    dissolved_gdf = gpd.GeoDataFrame(
        [{"region_id": region_config.id, "name": region_config.name}],
        geometry=[dissolved_geom],
        crs=region_config.crs_geographic
    )

    # Save to local cache
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    dissolved_gdf.to_file(cache_path, driver="GeoJSON")
    logger.info("Saved dissolved boundary to cache: %s", cache_path)
    return dissolved_gdf


def filter_points_within_boundary(
    df: gpd.pd.DataFrame,
    boundary_gdf: gpd.GeoDataFrame,
    lat_col: str = "latitude",
    lon_col: str = "longitude",
    drop_outside: bool = True
) -> gpd.pd.DataFrame:
    """Filter records by strict point-in-polygon containment against the boundary.
    
    Rejects or drops any record outside the polygon.
    """
    if df.empty:
        return df

    boundary_geom = unary_union(boundary_gdf.geometry)
    points = [Point(xy) for xy in zip(df[lon_col], df[lat_col])]
    points_gdf = gpd.GeoDataFrame(df, geometry=points, crs="EPSG:4326")

    # Spatial containment check
    inside_mask = points_gdf.geometry.within(boundary_geom)
    dropped_count = (~inside_mask).sum()

    if dropped_count > 0:
        logger.info("Dropped %d records lying outside the Western Ghats polygon boundary.", dropped_count)

    if drop_outside:
        filtered = points_gdf[inside_mask].copy()
        # Drop temporary geometry column to return clean DataFrame if desired
        if "geometry" in df.columns:
            return filtered
        return filtered.drop(columns=["geometry"])
    
    points_gdf["is_inside_boundary"] = inside_mask
    return points_gdf
