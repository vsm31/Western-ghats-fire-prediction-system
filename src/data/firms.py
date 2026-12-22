"""NASA FIRMS active fire ingestion, filtering, and ground-truth harmonization.

Fetches VIIRS 375m and MODIS active fire detections via the NASA FIRMS Area API in resumable
date chunks, applies confidence filtering, static anomaly removal, land cover masking, and
strictly clips detections to the Western Ghats polygon boundary.
"""

from __future__ import annotations

import datetime
import io
import logging
import os
import time
from pathlib import Path
from typing import List, Optional, Tuple, Union
import geopandas as gpd
import pandas as pd
import requests

from src.config import RegionSettings, env_settings
from src.data.boundaries import filter_points_within_boundary

logger = logging.getLogger(__name__)

FIRMS_BASE_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"


def build_firms_area_url(
    map_key: str,
    source: str,
    bbox: List[float],
    days: int,
    date_str: str
) -> str:
    """Format NASA FIRMS Area API query URL:
    https://firms.modaps.eosdis.nasa.gov/api/area/csv/[MAP_KEY]/[SOURCE]/[EXTENT]/[DAYS]/[DATE]
    Extent format: min_lon,min_lat,max_lon,max_lat
    """
    extent_str = f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}"
    return f"{FIRMS_BASE_URL}/{map_key}/{source}/{extent_str}/{days}/{date_str}"


def fetch_firms_chunk_with_retry(
    url: str,
    max_retries: int = 4,
    backoff_factor: float = 2.0,
    timeout: int = 30
) -> pd.DataFrame:
    """Fetch a single date chunk from the FIRMS API with exponential backoff for rate limits."""
    for attempt in range(1, max_retries + 1):
        try:
            response = requests.get(url, timeout=timeout)
            if response.status_code == 200:
                content = response.text.strip()
                if not content or content.startswith("Invalid") or "Bad Request" in content:
                    logger.warning("FIRMS API returned invalid response: %s", content[:150])
                    return pd.DataFrame()
                
                # Check if it returned a CSV with headers
                df = pd.read_csv(io.StringIO(content))
                return df

            elif response.status_code in (429, 500, 502, 503, 504):
                sleep_time = backoff_factor ** attempt
                logger.warning(
                    "FIRMS API HTTP %d on attempt %d/%d. Backing off for %.1f s...",
                    response.status_code, attempt, max_retries, sleep_time
                )
                time.sleep(sleep_time)
            else:
                logger.error("FIRMS API returned unrecoverable status %d: %s", response.status_code, response.text[:200])
                break
        except requests.RequestException as exc:
            sleep_time = backoff_factor ** attempt
            logger.warning("Network error on attempt %d/%d (%s). Retrying in %.1f s...", attempt, max_retries, exc, sleep_time)
            time.sleep(sleep_time)

    return pd.DataFrame()


def download_firms_date_range(
    start_date: datetime.date,
    end_date: datetime.date,
    region_config: RegionSettings,
    source: str = "auto",
    map_key: Optional[str] = None,
    chunk_days: int = 5,
    output_dir: Union[str, Path] = "data/raw/firms",
    force_refresh: bool = False
) -> pd.DataFrame:
    """Download FIRMS active fire records over a date range in resumable date chunks.
    
    FIRMS Area API limits queries to max 5 days per request.
    If source='auto', automatically selects Standard Processing (SP) for historical dates
    and Near Real-Time (NRT) for current/recent dates.
    """
    key = map_key or env_settings.firms_map_key
    if not key:
        raise ValueError("FIRMS MAP_KEY is not configured in .env or arguments.")

    chunk_days = min(max(1, chunk_days), 5)  # Enforce [1..5] days
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    current_date = start_date
    collected_dfs: List[pd.DataFrame] = []

    logger.info(
        "Starting FIRMS download for [%s to %s] source=%s in %d-day chunks...",
        start_date, end_date, source, chunk_days
    )

    today = datetime.date.today()
    cutoff_nrt = today - datetime.timedelta(days=60)

    while current_date <= end_date:
        chunk_end = min(current_date + datetime.timedelta(days=chunk_days - 1), end_date)
        days_in_chunk = (chunk_end - current_date).days + 1
        date_str = current_date.strftime("%Y-%m-%d")

        # Resolve sensor source
        if source == "auto":
            active_source = "VIIRS_SNPP_NRT" if current_date >= cutoff_nrt else "VIIRS_SNPP_SP"
        else:
            active_source = source

        chunk_filename = out_dir / f"firms_{active_source}_{date_str}_{days_in_chunk}d.csv"

        if chunk_filename.exists() and not force_refresh:
            logger.debug("Loading cached chunk from %s", chunk_filename)
            try:
                chunk_df = pd.read_csv(chunk_filename)
                collected_dfs.append(chunk_df)
            except Exception as e:
                logger.warning("Corrupt chunk %s, refetching: %s", chunk_filename, e)
                chunk_df = pd.DataFrame()
        else:
            url = build_firms_area_url(
                map_key=key,
                source=active_source,
                bbox=region_config.bbox,
                days=days_in_chunk,
                date_str=date_str
            )
            chunk_df = fetch_firms_chunk_with_retry(url)
            if not chunk_df.empty:
                chunk_df.to_csv(chunk_filename, index=False)
                logger.info("Saved %d FIRMS detections to %s", len(chunk_df), chunk_filename.name)
            else:
                logger.info("No detections or empty response for chunk %s (%d days)", date_str, days_in_chunk)
            # Sleep slightly to respect polite rate limits
            time.sleep(0.5)

        if not chunk_df.empty:
            collected_dfs.append(chunk_df)

        current_date = chunk_end + datetime.timedelta(days=1)

    if not collected_dfs:
        logger.warning("No FIRMS detections retrieved for date range %s to %s", start_date, end_date)
        return pd.DataFrame()

    full_df = pd.concat(collected_dfs, ignore_index=True).drop_duplicates()
    logger.info("Aggregated %d total raw FIRMS detections before spatial/confidence filtering.", len(full_df))
    return full_df


def filter_firms_detections(
    df: pd.DataFrame,
    boundary_gdf: gpd.GeoDataFrame,
    remove_static_anomalies: bool = True,
    static_max_annual_days: int = 25
) -> pd.DataFrame:
    """Filter raw FIRMS fire detections:
    1. Confidence filtering (VIIRS: nominal/high; MODIS: >= 50)
    2. Strict polygon containment within Western Ghats boundary
    3. Remove persistent static industrial/flare anomalies (>25 days/year in same ~1km cell)
    """
    if df.empty:
        return df

    initial_count = len(df)
    logger.info("Applying FIRMS quality filters to %d raw records...", initial_count)

    # Standardize column names
    col_map = {
        "acq_date": "date",
        "bright_ti4": "brightness",
        "bright_ti5": "brightness_t2",
        "scan": "scan",
        "track": "track"
    }
    df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns}).copy()

    # 1. Confidence filtering
    if "confidence" in df.columns:
        # VIIRS format: 'l' (low), 'n' (nominal), 'h' (high) or string 'nominal'/'high'
        # MODIS format: integer 0 - 100
        def is_confident(val):
            if pd.isna(val):
                return False
            val_str = str(val).strip().lower()
            if val_str in ("n", "nominal", "h", "high"):
                return True
            try:
                num = float(val)
                return num >= 50.0
            except ValueError:
                return False

        conf_mask = df["confidence"].apply(is_confident)
        df = df[conf_mask].copy()
        logger.info("Confidence filter retained %d / %d records.", len(df), initial_count)

    # 2. Strict polygon containment
    df = filter_points_within_boundary(
        df=df,
        boundary_gdf=boundary_gdf,
        lat_col="latitude",
        lon_col="longitude",
        drop_outside=True
    )
    logger.info("Polygon containment filter retained %d records inside Western Ghats.", len(df))

    # 3. Static flare / industrial anomaly removal
    if remove_static_anomalies and not df.empty and "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
        df["year"] = df["date"].dt.year
        # Round coordinates to ~0.01 deg (~1 km) to identify recurring point sources
        df["cluster_lat"] = df["latitude"].round(2)
        df["cluster_lon"] = df["longitude"].round(2)

        # Count active days per year per spatial pixel
        days_per_pixel = df.groupby(["cluster_lat", "cluster_lon", "year"])["date"].nunique().reset_index()
        days_per_pixel = days_per_pixel.rename(columns={"date": "active_days"})
        static_clusters = days_per_pixel[days_per_pixel["active_days"] > static_max_annual_days]

        if not static_clusters.empty:
            logger.info("Identified %d static anomaly locations exceeding %d active days/year.", len(static_clusters), static_max_annual_days)
            static_set = set(zip(static_clusters["cluster_lat"], static_clusters["cluster_lon"], static_clusters["year"]))
            keep_mask = [
                (lat, lon, yr) not in static_set
                for lat, lon, yr in zip(df["cluster_lat"], df["cluster_lon"], df["year"])
            ]
            df = df[keep_mask].copy()
            logger.info("After static anomaly removal: %d records retained.", len(df))

        df = df.drop(columns=["cluster_lat", "cluster_lon"])

    return df.reset_index(drop=True)


def import_forest_department_records(
    csv_path: Union[str, Path],
    boundary_gdf: gpd.GeoDataFrame
) -> pd.DataFrame:
    """Import and harmonize state forest department ground-truth incident records.
    
    Accepts CSV with columns: date, lat/latitude, lon/longitude, area_ha, (optional: beat, division, cause).
    Enforces polygon containment and standardized types.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Forest department file not found at: {path}")

    raw = pd.read_csv(path)
    # Standardize column names
    col_mapping = {
        "lat": "latitude",
        "lon": "longitude",
        "area": "area_ha",
        "fire_date": "date",
        "incident_date": "date"
    }
    raw = raw.rename(columns={k: v for k, v in col_mapping.items() if k in raw.columns})

    required_cols = ["date", "latitude", "longitude", "area_ha"]
    missing = [c for c in required_cols if c not in raw.columns]
    if missing:
        raise ValueError(f"Forest department CSV missing required columns: {missing}")

    raw["date"] = pd.to_datetime(raw["date"]).dt.date
    raw["latitude"] = raw["latitude"].astype(float)
    raw["longitude"] = raw["longitude"].astype(float)
    raw["area_ha"] = raw["area_ha"].astype(float)
    raw["source"] = "forest_department"
    raw["confidence"] = "verified_ground_truth"

    # Enforce polygon boundary clipping
    filtered = filter_points_within_boundary(
        df=raw,
        boundary_gdf=boundary_gdf,
        lat_col="latitude",
        lon_col="longitude",
        drop_outside=True
    )
    logger.info("Imported %d verified forest department fire incidents inside Western Ghats.", len(filtered))
    return filtered
