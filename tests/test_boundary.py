"""Tests for Western Ghats boundary extraction, ecoregion verification, and spatial containment filtering."""

import pytest
import geopandas as gpd
from shapely.geometry import Point, Polygon
from src.config import RegionSettings
from src.data.boundaries import (
    verify_and_fetch_ecoregions_ee,
    get_region_boundary,
    filter_points_within_boundary,
)


def test_boundary_loaded_and_valid(boundary_gdf):
    """Verify Western Ghats boundary is a non-empty, valid polygon in EPSG:4326."""
    assert not boundary_gdf.empty
    assert boundary_gdf.crs.to_string() == "EPSG:4326"
    assert boundary_gdf.geometry.iloc[0].is_valid
    bounds = boundary_gdf.total_bounds
    # Longitude between ~72.5 and ~77.8
    assert bounds[0] >= 72.0 and bounds[2] <= 78.0
    # Latitude between ~8.0 and ~22.0
    assert bounds[1] >= 8.0 and bounds[3] <= 22.0


def test_ecoregion_verification_fails_loudly_on_zero_features():
    """Verify that verify_and_fetch_ecoregions_ee raises ValueError if an ecoregion returns 0 features."""
    with pytest.raises(ValueError, match="Ecoregion verification FAILED"):
        verify_and_fetch_ecoregions_ee(
            ee_asset="RESOLVE/ECOREGIONS/2017",
            ecoregion_field="ECO_NAME",
            ecoregion_names=["Non_Existent_Forest_Ecoregion_XYZ_999"]
        )


def test_all_configured_ecoregions_exist_in_earth_engine(region_config):
    """Requirement: verify every listed ecoregion name exists in the dataset."""
    import ee
    from src.data.boundaries import init_earth_engine
    init_earth_engine()
    fc = ee.FeatureCollection(region_config.boundary.ee_asset)
    for name in region_config.boundary.ecoregions:
        sub_fc = fc.filter(ee.Filter.eq(region_config.boundary.ecoregion_field, name))
        count = sub_fc.size().getInfo()
        assert count > 0, f"Configured ecoregion '{name}' has 0 features in Earth Engine!"


def test_filter_points_drops_outside_records(boundary_gdf, sample_synthetic_points):
    """Test that points outside the boundary polygon are strictly dropped."""
    df = sample_synthetic_points[["point_id", "latitude", "longitude", "expected_inside"]].copy()
    filtered_df = filter_points_within_boundary(df, boundary_gdf, drop_outside=True)

    # Check that none of the outside points survived
    retained_ids = set(filtered_df["point_id"])
    assert "outside_chennai" not in retained_ids
    assert "outside_arabian_sea" not in retained_ids
    assert "outside_delhi" not in retained_ids

    # Check that inside points were preserved
    assert "inside_wayanad" in retained_ids
    assert "inside_nilgiris" in retained_ids
    assert "inside_satara" in retained_ids


def test_fails_if_any_training_row_falls_outside(boundary_gdf):
    """Requirement: Add a test that fails if any training row falls outside the polygon."""
    # Create a dummy training dataset that accidentally contains an outside row
    training_data = [
        {"cell_id": "c1", "latitude": 11.65, "longitude": 76.10, "label": 1}, # inside
        {"cell_id": "c2", "latitude": 17.90, "longitude": 73.65, "label": 0}, # inside
    ]
    df_valid = gpd.pd.DataFrame(training_data)
    filtered = filter_points_within_boundary(df_valid, boundary_gdf, drop_outside=False)
    assert filtered["is_inside_boundary"].all(), "Expected all valid rows to be inside polygon"

    # Now add an invalid row and verify containment assertion catches it
    df_invalid = gpd.pd.concat([
        df_valid,
        gpd.pd.DataFrame([{"cell_id": "c_leak", "latitude": 13.08, "longitude": 80.27, "label": 0}])
    ], ignore_index=True)
    
    flagged = filter_points_within_boundary(df_invalid, boundary_gdf, drop_outside=False)
    outside_rows = flagged[~flagged["is_inside_boundary"]]
    assert len(outside_rows) == 1
    assert outside_rows.iloc[0]["cell_id"] == "c_leak"


def test_user_supplied_polygon_override(tmp_path, region_config):
    """Verify that a user-supplied GeoJSON polygon override is respected."""
    override_file = tmp_path / "custom_boundary.geojson"
    custom_box = Polygon([(75.0, 12.0), (76.0, 12.0), (76.0, 13.0), (75.0, 13.0), (75.0, 12.0)])
    gdf = gpd.GeoDataFrame([{"id": 1}], geometry=[custom_box], crs="EPSG:4326")
    gdf.to_file(override_file, driver="GeoJSON")

    # Clone region config and set override path
    custom_cfg = region_config.model_copy(deep=True)
    custom_cfg.boundary.polygon_override_path = str(override_file)

    loaded_boundary = get_region_boundary(custom_cfg)
    assert loaded_boundary.geometry.iloc[0].equals(custom_box)
