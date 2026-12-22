"""Pytest fixtures and test environment setup."""

import pytest
import geopandas as gpd
from shapely.geometry import box, Polygon, Point
from pathlib import Path
import sys

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import load_region_config, RegionSettings
from src.data.boundaries import get_region_boundary


@pytest.fixture(scope="session")
def region_config() -> RegionSettings:
    """Load the western_ghats region configuration."""
    return load_region_config("western_ghats")


@pytest.fixture(scope="session")
def boundary_gdf(region_config) -> gpd.GeoDataFrame:
    """Load the cached Western Ghats boundary GeoDataFrame."""
    return get_region_boundary(region_config)


@pytest.fixture
def sample_synthetic_points() -> gpd.GeoDataFrame:
    """Generate synthetic spatial points: some known to be inside Western Ghats, some outside."""
    # Points inside Western Ghats:
    # 1. Wayanad, Kerala (lat ~11.6, lon ~76.1)
    # 2. Nilgiris, Tamil Nadu (lat ~11.4, lon ~76.7)
    # 3. Mahabaleshwar / Satara, Maharashtra (lat ~17.9, lon ~73.6)
    # Points outside Western Ghats:
    # 4. Chennai, Tamil Nadu (lat ~13.08, lon ~80.27) -> East Coast, outside
    # 5. Arabian Sea offshore (lat ~14.0, lon ~71.0) -> Outside
    # 6. New Delhi (lat ~28.6, lon ~77.2) -> Far North, outside
    data = [
        {"point_id": "inside_wayanad", "latitude": 11.65, "longitude": 76.10, "expected_inside": True},
        {"point_id": "inside_nilgiris", "latitude": 11.40, "longitude": 76.70, "expected_inside": True},
        {"point_id": "inside_satara", "latitude": 17.90, "longitude": 73.65, "expected_inside": True},
        {"point_id": "outside_chennai", "latitude": 13.08, "longitude": 80.27, "expected_inside": False},
        {"point_id": "outside_arabian_sea", "latitude": 14.00, "longitude": 71.00, "expected_inside": False},
        {"point_id": "outside_delhi", "latitude": 28.61, "longitude": 77.20, "expected_inside": False},
    ]
    df = gpd.pd.DataFrame(data)
    gdf = gpd.GeoDataFrame(df, geometry=[Point(xy) for xy in zip(df["longitude"], df["latitude"])], crs="EPSG:4326")
    return gdf
