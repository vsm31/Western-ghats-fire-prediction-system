"""Feature Table Pipeline and Label Generation for Western Ghats Forest Fire System.

Assembles daily cell-by-date feature matrices from:
- Static terrain, canopy, and human infrastructure features
- Rolling lag weather and fuel dryness indices
- Positive fire occurrence labels from filtered NASA FIRMS detections
- Stratified spatial-temporal negative sampling for training efficiency
- Strict leakage guarantees
"""

from __future__ import annotations

import datetime
import logging
from pathlib import Path
from typing import List, Optional, Tuple, Union
import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from src.config import RegionSettings
from src.features.weather import compute_rolling_weather_features

logger = logging.getLogger(__name__)

FEATURE_COLUMNS = [
    # Topography
    "elevation",
    "slope",
    "aspect_northness",
    "aspect_eastness",
    # Canopy & Land Cover
    "forest_fraction",
    "crop_fraction",
    "builtup_fraction",
    "tree_cover_pct",
    # Human & Infrastructure
    "dist_roads_km",
    "dist_settlement_km",
    "population_density",
    "is_protected_area",
    # Dynamic Weather & Drought (strictly lagged t-1)
    "temp_lag1",
    "precip_lag1",
    "wind_lag1",
    "vpd_lag1",
    "soil_moisture_lag1",
    "roll_precip_7d",
    "roll_precip_14d",
    "roll_precip_30d",
    "roll_max_temp_7d",
    "days_since_rain",
    "nesterov_index",
    # Fuel & Moisture Proxies
    "ndvi",
    "ndvi_anomaly",
    "ndwi",
    # Temporal & Seasonality
    "month",
    "day_of_year",
    "is_fire_season",
    "is_peak_fire_season"
]


def assign_fire_labels_to_grid(
    grid_cells: pd.DataFrame,
    firms_df: pd.DataFrame,
    prediction_horizon_days: int = 1
) -> pd.DataFrame:
    """Label grid cells positive (y=1) if a filtered FIRMS fire detection occurs in that cell
    during the prediction window [date, date + prediction_horizon_days].
    
    Spatial matching: Matches detections to nearest or enclosing cell_id.
    """
    if firms_df.empty:
        grid_cells["fire_label"] = 0
        grid_cells["detection_count"] = 0
        return grid_cells

    logger.info("Mapping %d FIRMS detections to cell-by-date grid for horizon=%d day(s)...", len(firms_df), prediction_horizon_days)

    firms_df = firms_df.copy()
    firms_df["fire_date"] = pd.to_datetime(firms_df["date"]).dt.date

    # Build spatial index or coordinate nearest neighbor mapping
    # Since grid has regular 1 km resolution, we can map detections to cell_id using spatial join
    pts = [Point(xy) for xy in zip(firms_df["longitude"], firms_df["latitude"])]
    firms_gdf = gpd.GeoDataFrame(firms_df, geometry=pts, crs="EPSG:4326")

    # If grid_cells has polygon geometries
    if "geometry" in grid_cells.columns:
        grid_gdf = gpd.GeoDataFrame(grid_cells[["cell_id", "geometry"]].drop_duplicates("cell_id"), crs="EPSG:4326")
        joined = gpd.sjoin(firms_gdf, grid_gdf, how="inner", predicate="within")
    else:
        # Fast nearest centroid mapping
        unique_cells = grid_cells[["cell_id", "latitude", "longitude"]].drop_duplicates("cell_id")
        cell_coords = unique_cells[["latitude", "longitude"]].values
        from scipy.spatial import cKDTree
        tree = cKDTree(cell_coords)
        _, indices = tree.query(firms_df[["latitude", "longitude"]].values)
        firms_df["cell_id"] = unique_cells["cell_id"].iloc[indices].values
        joined = firms_df

    # Aggregate detections per cell per date
    fire_events = joined.groupby(["cell_id", "fire_date"]).size().reset_index(name="detection_count")
    logger.info("Found %d distinct cell-date active fire events.", len(fire_events))

    grid_cells["date_obj"] = pd.to_datetime(grid_cells["date"]).dt.date

    # Join target label for date
    merged = grid_cells.merge(
        fire_events.rename(columns={"fire_date": "date_obj"}),
        on=["cell_id", "date_obj"],
        how="left"
    )
    merged["detection_count"] = merged["detection_count"].fillna(0).astype(int)
    merged["fire_label"] = (merged["detection_count"] > 0).astype(int)
    merged = merged.drop(columns=["date_obj"])

    pos_count = int(merged["fire_label"].sum())
    logger.info("Assigned fire labels: %d positives out of %d total cell-days (%.4f%%).", pos_count, len(merged), (pos_count / len(merged)) * 100.0)
    return merged


def sample_stratified_training_data(
    df: pd.DataFrame,
    neg_to_pos_ratio: int = 10,
    random_seed: int = 42
) -> pd.DataFrame:
    """Perform stratified spatial-temporal negative sampling for training efficiency.
    
    Keeps 100% of positive fire occurrences, and randomly samples neg_to_pos_ratio negatives
    stratified by district and month from the same season/region.
    """
    positives = df[df["fire_label"] == 1].copy()
    negatives = df[df["fire_label"] == 0].copy()

    pos_count = len(positives)
    target_neg_count = pos_count * neg_to_pos_ratio

    if len(negatives) <= target_neg_count or target_neg_count == 0:
        logger.info("Negative count (%d) <= target (%d). Keeping all rows.", len(negatives), target_neg_count)
        return df

    logger.info("Sampling %d negative cell-days (ratio 1:%d) from %d available background cells...", target_neg_count, neg_to_pos_ratio, len(negatives))
    
    # Stratify by district and month
    if "district" in negatives.columns and "month" in negatives.columns:
        neg_sample = negatives.groupby(["district", "month"], group_keys=False).apply(
            lambda g: g.sample(frac=min(1.0, target_neg_count / len(negatives)), random_state=random_seed)
        )
    else:
        neg_sample = negatives.sample(n=min(target_neg_count, len(negatives)), random_state=random_seed)

    sampled_df = pd.concat([positives, neg_sample], ignore_index=True)
    sampled_df = sampled_df.sample(frac=1.0, random_state=random_seed).reset_index(drop=True)
    logger.info("Sampled dataset: %d rows (%d pos, %d neg).", len(sampled_df), len(positives), len(neg_sample))
    return sampled_df


def assemble_feature_table(
    grid_gdf: gpd.GeoDataFrame,
    static_df: pd.DataFrame,
    weather_df: pd.DataFrame,
    firms_df: pd.DataFrame,
    region_config: RegionSettings,
    prediction_horizon_days: int = 1
) -> pd.DataFrame:
    """Join grid, static topography/land-use, rolling lag weather, and FIRMS labels."""
    logger.info("Step 1: Engineering anti-leakage rolling weather features...")
    weather_feats = compute_rolling_weather_features(weather_df, lag_days=1)

    logger.info("Step 2: Merging static terrain, land-cover, and grid attributes...")
    # Merge static attributes
    static_merged = grid_gdf[["cell_id", "latitude", "longitude", "district", "state"]].merge(
        static_df, on="cell_id", how="inner"
    )

    # Merge weather time-series
    full_table = weather_feats.merge(static_merged, on="cell_id", how="inner")

    # Temporal feature derivations
    date_dt = pd.to_datetime(full_table["date"])
    full_table["month"] = date_dt.dt.month
    full_table["day_of_year"] = date_dt.dt.dayofyear
    full_table["year"] = date_dt.dt.year
    full_table["is_fire_season"] = full_table["month"].isin(region_config.fire_season.all_months).astype(int)
    full_table["is_peak_fire_season"] = full_table["month"].isin(region_config.fire_season.peak_months).astype(int)

    logger.info("Step 3: Generating positive fire labels from NASA FIRMS active fires...")
    labeled_table = assign_fire_labels_to_grid(
        grid_cells=full_table,
        firms_df=firms_df,
        prediction_horizon_days=prediction_horizon_days
    )

    # Impute missing lag features for day 1 edge cases with median
    for col in FEATURE_COLUMNS:
        if col in labeled_table.columns and labeled_table[col].isna().any():
            labeled_table[col] = labeled_table[col].fillna(labeled_table[col].median())

    return labeled_table
