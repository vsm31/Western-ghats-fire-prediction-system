"""Integration tests for FastAPI endpoints."""

import pytest
from fastapi.testclient import TestClient
from src.api.main import app


@pytest.fixture(scope="module")
def client():
    """Create test client for FastAPI application."""
    with TestClient(app) as c:
        yield c


def test_get_health(client):
    """Verify GET /health returns 200 and healthy status."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("healthy", "degraded")
    assert data["version"] == "1.0.0"
    assert "western_ghats" in data["available_regions"]


def test_get_regions(client):
    """Verify GET /regions lists configured region metadata."""
    response = client.get("/regions")
    assert response.status_code == 200
    regions = response.json()
    assert len(regions) >= 1
    wg = next((r for r in regions if r["id"] == "western_ghats"), None)
    assert wg is not None
    assert wg["crs_projected"] == "EPSG:32643"
    assert len(wg["bbox"]) == 4
    assert len(wg["ecoregions"]) == 4


def test_get_risk_geojson(client):
    """Verify GET /risk returns a valid GeoJSON FeatureCollection."""
    response = client.get("/risk?region=western_ghats")
    assert response.status_code == 200
    geojson = response.json()
    assert geojson["type"] == "FeatureCollection"
    assert "features" in geojson
    if len(geojson["features"]) > 0:
        f = geojson["features"][0]
        assert f["type"] == "Feature"
        assert "risk_score" in f["properties"]
        assert "risk_level" in f["properties"]
        assert "district" in f["properties"]


def test_get_risk_point(client):
    """Verify GET /risk/point returns nearest cell risk and contributing factors."""
    # Query Wayanad coordinates (11.65, 76.10)
    response = client.get("/risk/point?lat=11.65&lon=76.10&region=western_ghats")
    assert response.status_code == 200
    data = response.json()
    assert "matched_cell_id" in data
    assert "risk_score" in data
    assert "risk_level" in data
    assert "top_contributing_factors" in data
    assert isinstance(data["top_contributing_factors"], list)


def test_get_active_fires(client):
    """Verify GET /fires returns GeoJSON detections."""
    response = client.get("/fires?region=western_ghats")
    assert response.status_code == 200
    geojson = response.json()
    assert geojson["type"] == "FeatureCollection"
    assert "features" in geojson


def test_get_alerts(client):
    """Verify GET /alerts returns alert list."""
    response = client.get("/alerts?region=western_ghats")
    assert response.status_code == 200
    alerts = response.json()
    assert isinstance(alerts, list)


def test_exact_region_resolution(client):
    """Verify GET /risk/point returns exact region names and districts instead of fallback Kolhapur."""
    # 1. Kalyan / Thane area
    res_kalyan = client.get("/risk/point?lat=19.2437&lon=73.1355&region=western_ghats")
    assert res_kalyan.status_code == 200
    data_kalyan = res_kalyan.json()
    assert data_kalyan["district"] == "Thane"
    assert data_kalyan["state"] == "Maharashtra"
    assert "Kalyan" in (data_kalyan["place_name"] or "") or "Ambivali" in (data_kalyan["place_name"] or "")
    assert data_kalyan["district"] != "Kolhapur"

    # 2. User clicked coordinate (WG_016405 near Kalyan/Shahapur)
    res_cell = client.get("/risk/point?lat=19.3804&lon=73.3686&region=western_ghats")
    assert res_cell.status_code == 200
    data_cell = res_cell.json()
    assert data_cell["district"] == "Thane"
    assert data_cell["state"] == "Maharashtra"
    assert data_cell["district"] != "Kolhapur"

    # 3. Raigad / Karjat
    res_karjat = client.get("/risk/point?lat=18.9102&lon=73.3283&region=western_ghats")
    assert res_karjat.status_code == 200
    assert res_karjat.json()["district"] == "Raigad"

    # 4. Actual Kolhapur
    res_kolhapur = client.get("/risk/point?lat=16.7050&lon=74.2433&region=western_ghats")
    assert res_kolhapur.status_code == 200
    assert res_kolhapur.json()["district"] == "Kolhapur"

