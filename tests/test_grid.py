"""Tests for regular equal-area metric grid generation and district assignment."""

import pytest
import geopandas as gpd
from src.config import RegionSettings
from src.data.grid import get_or_build_grid, assign_district_and_state


def test_assign_district_and_state():
    """Verify lat/lon coordinates map correctly to priority districts and states."""
    # Wayanad, Kerala (~11.6, 76.1)
    dist, state = assign_district_and_state(11.6, 76.1)
    assert dist == "Wayanad"
    assert state == "Kerala"

    # Pune, Maharashtra (~18.5, 73.8)
    dist, state = assign_district_and_state(18.5, 73.8)
    assert dist == "Pune"
    assert state == "Maharashtra"


def test_grid_structure_and_containment(region_config, boundary_gdf):
    """Verify grid cells conform to equal-area projection and containment rules."""
    # Test on the 5000m test grid to run in milliseconds
    grid_gdf = get_or_build_grid(
        region_config=region_config,
        boundary_gdf=boundary_gdf,
        subsample_resolution_meters=5000
    )
    assert not grid_gdf.empty
    assert "cell_id" in grid_gdf.columns
    assert "latitude" in grid_gdf.columns
    assert "longitude" in grid_gdf.columns
    assert "district" in grid_gdf.columns
    assert "state" in grid_gdf.columns
    assert "area_km2" in grid_gdf.columns

    # Verify cell IDs are unique
    assert grid_gdf["cell_id"].nunique() == len(grid_gdf)
    assert grid_gdf["cell_id"].iloc[0].startswith("WG_")

    # Verify bounds are within Western Ghats corridor
    assert grid_gdf["latitude"].min() >= 8.0
    assert grid_gdf["latitude"].max() <= 22.0
    assert grid_gdf["longitude"].min() >= 72.0
    assert grid_gdf["longitude"].max() <= 78.0
