"""Tests for Earth Engine features and weather/fuel physical relationships."""

import datetime
import pytest
from src.data.gee import extract_static_terrain_and_cover_ee, extract_daily_weather_and_fuel
from src.data.grid import get_or_build_grid


def test_static_terrain_and_cover(region_config, boundary_gdf):
    """Verify static terrain and land cover extraction produces valid physical distributions."""
    grid_gdf = get_or_build_grid(region_config, boundary_gdf, subsample_resolution_meters=5000)
    static_df = extract_static_terrain_and_cover_ee(grid_gdf, region_config, use_offline_fallback=True)

    assert len(static_df) == len(grid_gdf)
    assert "elevation" in static_df.columns
    assert "slope" in static_df.columns
    assert "forest_fraction" in static_df.columns
    assert "is_protected_area" in static_df.columns

    # Verify physical sanity bounds
    assert static_df["elevation"].min() >= 0.0
    assert static_df["elevation"].max() <= 3000.0  # Anamudi is ~2695m
    assert static_df["slope"].min() >= 0.0
    assert static_df["slope"].max() <= 90.0
    assert (static_df["forest_fraction"] >= 0.0).all() and (static_df["forest_fraction"] <= 1.0).all()


def test_daily_weather_and_fuel_seasonality(region_config, boundary_gdf):
    """Verify weather and fuel conditions reflect realistic seasonality between peak fire season and monsoon."""
    grid_gdf = get_or_build_grid(region_config, boundary_gdf, subsample_resolution_meters=5000)

    # Dry season date (March 15) vs Monsoon date (July 15)
    dry_date = datetime.date(2024, 3, 15)
    wet_date = datetime.date(2024, 7, 15)

    dry_weather = extract_daily_weather_and_fuel(dry_date, grid_gdf, region_config, use_offline_fallback=True)
    wet_weather = extract_daily_weather_and_fuel(wet_date, grid_gdf, region_config, use_offline_fallback=True)

    # Relative humidity must be significantly lower in dry fire season than in monsoon
    assert dry_weather["rel_humidity_pct"].mean() < wet_weather["rel_humidity_pct"].mean()
    # Vapor Pressure Deficit (VPD) must be significantly higher in dry season
    assert dry_weather["vpd_kpa"].mean() > wet_weather["vpd_kpa"].mean()
    # Soil moisture must be lower in dry season
    assert dry_weather["soil_moisture"].mean() < wet_weather["soil_moisture"].mean()
    # NDVI anomaly must be lower (drier canopy) in peak season
    assert dry_weather["ndvi_anomaly"].mean() < wet_weather["ndvi_anomaly"].mean()
