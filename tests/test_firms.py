"""Tests for NASA FIRMS data ingestion, confidence filtering, and forest department incident imports."""

import datetime
import pytest
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from src.data.firms import (
    build_firms_area_url,
    filter_firms_detections,
    import_forest_department_records
)


def test_build_firms_area_url():
    """Verify FIRMS URL formatting conforms to API specification."""
    url = build_firms_area_url(
        map_key="TEST_KEY_123",
        source="VIIRS_SNPP_SP",
        bbox=[72.5, 8.0, 77.8, 21.5],
        days=3,
        date_str="2024-03-01"
    )
    assert url == "https://firms.modaps.eosdis.nasa.gov/api/area/csv/TEST_KEY_123/VIIRS_SNPP_SP/72.5,8.0,77.8,21.5/3/2024-03-01"


def test_firms_confidence_and_static_filter(boundary_gdf):
    """Verify confidence filtering and static anomaly removal."""
    # Synthetic FIRMS detections:
    # 1. High confidence, inside Wayanad
    # 2. Low confidence, inside Wayanad -> should be dropped
    # 3. High confidence, outside Chennai -> should be dropped
    # 4. Repeated static detections at identical pixel across >25 days -> should be dropped
    records = [
        {"latitude": 11.65, "longitude": 76.10, "confidence": "high", "acq_date": "2024-03-01", "id": "valid_high"},
        {"latitude": 11.66, "longitude": 76.11, "confidence": "low", "acq_date": "2024-03-01", "id": "drop_low_conf"},
        {"latitude": 13.08, "longitude": 80.27, "confidence": "high", "acq_date": "2024-03-01", "id": "drop_outside"},
    ]
    # Add recurring detections at static industrial location
    for d in range(1, 30):
        records.append({
            "latitude": 17.90, "longitude": 73.65, "confidence": "high",
            "acq_date": f"2024-01-{d:02d}", "id": f"static_flare_{d}"
        })

    df = pd.DataFrame(records)
    filtered = filter_firms_detections(df, boundary_gdf, remove_static_anomalies=True, static_max_annual_days=25)

    retained_ids = set(filtered["id"])
    assert "valid_high" in retained_ids
    assert "drop_low_conf" not in retained_ids
    assert "drop_outside" not in retained_ids
    # Recurring static detections should have been purged
    assert "static_flare_1" not in retained_ids


def test_import_forest_department_records(tmp_path, boundary_gdf):
    """Verify forest department CSV importer handles custom schemas and enforces polygon containment."""
    csv_file = tmp_path / "forest_dept_sample.csv"
    csv_content = """date,latitude,longitude,area_ha,division
2024-03-05,11.65,76.10,4.5,South Wayanad
2024-03-06,17.90,73.65,12.0,Satara
2024-03-07,13.08,80.27,1.0,Chennai_Coast_Outside
"""
    csv_file.write_text(csv_content, encoding="utf-8")

    imported = import_forest_department_records(csv_file, boundary_gdf)
    assert len(imported) == 2  # Chennai record outside boundary dropped
    assert "area_ha" in imported.columns
    assert "source" in imported.columns
    assert imported["source"].iloc[0] == "forest_department"
    assert imported["area_ha"].sum() == 16.5
