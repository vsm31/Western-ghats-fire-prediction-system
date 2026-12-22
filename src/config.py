"""Configuration manager for the Western Ghats Forest Fire System.

Loads region-specific YAML configurations and environment variables with strict typing.
Enforces that no region-specific constants or coordinates are hardcoded outside config files.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Automatically load environment variables from .env
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "configs" / "regions"


class GridSettings(BaseModel):
    resolution_meters: int = 1000
    cell_prefix: str = "WG"


class BoundarySettings(BaseModel):
    source_type: str = "earth_engine"
    ee_asset: str = "RESOLVE/ECOREGIONS/2017"
    ecoregion_field: str = "ECO_NAME"
    ecoregions: List[str]
    polygon_override_path: Optional[str] = None
    local_cache_path: str = "data/interim/western_ghats_boundary.geojson"
    grid_cache_path: str = "data/interim/western_ghats_grid.parquet"
    grid_geojson_cache_path: str = "data/interim/western_ghats_grid.geojson"


class FireSeasonSettings(BaseModel):
    all_months: List[int] = Field(default_factory=lambda: [12, 1, 2, 3, 4, 5])
    peak_months: List[int] = Field(default_factory=lambda: [2, 3, 4])
    off_season_months: List[int] = Field(default_factory=lambda: [6, 7, 8, 9, 10, 11])


class AlertThresholdSettings(BaseModel):
    medium: float = 0.40
    high: float = 0.65
    extreme: float = 0.85
    hysteresis_hours: int = 24


class RegionSettings(BaseModel):
    id: str
    name: str
    description: str
    bbox: List[float]  # [lon_min, lat_min, lon_max, lat_max]
    crs_projected: str
    crs_geographic: str = "EPSG:4326"
    grid: GridSettings
    boundary: BoundarySettings
    fire_season: FireSeasonSettings
    alert_thresholds: AlertThresholdSettings
    priority_districts: Dict[str, List[str]]


class AppEnvironmentSettings(BaseModel):
    firms_map_key: Optional[str] = Field(default_factory=lambda: os.getenv("FIRMS_MAP_KEY"))
    ee_project_id: Optional[str] = Field(default_factory=lambda: os.getenv("EE_PROJECT_ID"))
    cdsapi_url: Optional[str] = Field(default_factory=lambda: os.getenv("CDSAPI_URL"))
    cdsapi_key: Optional[str] = Field(default_factory=lambda: os.getenv("CDSAPI_KEY"))
    api_host: str = Field(default_factory=lambda: os.getenv("API_HOST", "0.0.0.0"))
    api_port: int = Field(default_factory=lambda: int(os.getenv("API_PORT", "8000")))
    database_url: str = Field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./data/fire_system.db")
    )
    alert_dry_run: bool = Field(
        default_factory=lambda: os.getenv("ALERT_DRY_RUN", "true").lower() in ("1", "true", "yes")
    )
    alert_notification_email: Optional[str] = Field(
        default_factory=lambda: os.getenv("ALERT_NOTIFICATION_EMAIL")
    )
    telegram_bot_token: Optional[str] = Field(
        default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN")
    )
    telegram_chat_id: Optional[str] = Field(
        default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID")
    )
    webhook_url: Optional[str] = Field(
        default_factory=lambda: os.getenv("WEBHOOK_URL")
    )


def list_available_regions() -> List[str]:
    """Scan the configs/regions directory for available region config files."""
    if not CONFIG_DIR.exists():
        return []
    return [p.stem for p in CONFIG_DIR.glob("*.yaml")]


def load_region_config(region_id: str = "western_ghats") -> RegionSettings:
    """Load and validate the region configuration YAML file."""
    config_file = CONFIG_DIR / f"{region_id}.yaml"
    if not config_file.exists():
        available = list_available_regions()
        raise FileNotFoundError(
            f"Region configuration '{region_id}' not found at {config_file}. "
            f"Available regions: {available}"
        )
    
    with open(config_file, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    
    if "region" not in data:
        raise ValueError(f"Root key 'region' missing in {config_file}")
    
    return RegionSettings(**data["region"])


# Global singleton instance for environment settings
env_settings = AppEnvironmentSettings()
