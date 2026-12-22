"""Pydantic schemas and response models for the FastAPI backend."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    timestamp: str
    version: str
    database_connected: bool
    model_loaded: bool
    loaded_model_version: Optional[str]
    available_regions: List[str]


class RegionSummary(BaseModel):
    id: str
    name: str
    description: str
    bbox: List[float]
    crs_projected: str
    crs_geographic: str
    grid_resolution_meters: int
    ecoregions: List[str]
    alert_thresholds: Dict[str, float]
    priority_districts: Dict[str, List[str]]


class PointRiskResponse(BaseModel):
    region_id: str
    date: str
    query_latitude: float
    query_longitude: float
    matched_cell_id: str
    cell_latitude: float
    cell_longitude: float
    district: str
    state: str
    place_name: Optional[str] = None
    formatted_location: Optional[str] = None
    subdistrict: Optional[str] = None
    risk_score: float
    risk_level: str
    top_contributing_factors: List[Dict[str, Any]]


class AlertItem(BaseModel):
    id: int
    region_id: str
    district: str
    alert_level: str
    max_risk: float
    cell_count: int
    triggered_at: str
    notification_status: str
    channels: List[str]


class GeoJSONFeature(BaseModel):
    type: str = "Feature"
    geometry: Dict[str, Any]
    properties: Dict[str, Any]


class GeoJSONFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: List[GeoJSONFeature]
    metadata: Optional[Dict[str, Any]] = None
