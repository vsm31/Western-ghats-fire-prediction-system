"""Tests for region configuration loading and schema validation."""

import pytest
from src.config import load_region_config, list_available_regions, RegionSettings


def test_load_western_ghats_config():
    """Verify western_ghats config loads correctly with all required sections."""
    cfg = load_region_config("western_ghats")
    assert isinstance(cfg, RegionSettings)
    assert cfg.id == "western_ghats"
    assert len(cfg.bbox) == 4
    assert cfg.bbox[0] < cfg.bbox[2]  # lon_min < lon_max
    assert cfg.bbox[1] < cfg.bbox[3]  # lat_min < lat_max
    assert cfg.grid.resolution_meters == 1000
    assert cfg.crs_projected == "EPSG:32643"
    assert len(cfg.boundary.ecoregions) == 4
    assert "South Western Ghats montane rain forests" in cfg.boundary.ecoregions
    assert "North Western Ghats moist deciduous forests" in cfg.boundary.ecoregions
    assert "Maharashtra" in cfg.priority_districts
    assert "Kerala" in cfg.priority_districts


def test_list_available_regions():
    """Verify list_available_regions discovers western_ghats."""
    regions = list_available_regions()
    assert "western_ghats" in regions


def test_nonexistent_region_raises():
    """Verify attempting to load a nonexistent region raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        load_region_config("nonexistent_region_xyz")
