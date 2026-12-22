# System Design Assumptions & Architecture Decisions

This document records the foundational assumptions, spatial conventions, modeling decisions, and operational trade-offs established across all engineering subsystems.

---

## 1. Geographic & Spatial Assumptions
1. **Region Scope & Extensibility**:
   - The Western Ghats boundary is defined strictly by the RESOLVE Ecoregions 2017 dataset (`RESOLVE/ECOREGIONS/2017`) for four selected eco-regions:
     - `South Western Ghats montane rain forests`
     - `North Western Ghats montane rain forests`
     - `South Western Ghats moist deciduous forests`
     - `North Western Ghats moist deciduous forests`
   - `Malabar Coast moist forests` is intentionally excluded to prevent high false-positive rates from coastal settlement burning and agricultural practices, but can be seamlessly appended in `configs/regions/western_ghats.yaml`.
   - All spatial data operations enforce point-in-polygon containment; bounding boxes (`[72.5, 8.0, 77.8, 21.5]`) act solely as an initial coarse filter for external API queries.
   - User-supplied shapefiles or GeoJSON polygons can override this via the `polygon_override` configuration key.

2. **Coordinate Reference System (CRS) & Grid**:
   - Equal-area projection: **EPSG:32643** (WGS 84 / UTM Zone 43N) is used as the primary projected metric CRS across the Western Ghats longitude corridor (72°E to 78°E) for accurate 1 km² cell calculations without distortion. Grid cells are indexed with deterministic IDs (`WG_X_Y` or H3/integer centroids) and stored with both UTM and WGS84 coordinates.
   - For fast spatial queries in the dashboard and API, centroids and bounding geometry are also preserved in EPSG:4326.

---

## 2. Data Sources & Ingestion
1. **NASA FIRMS Active Fires**:
   - Both VIIRS 375m (`VNP14IMGT`, `VJ114IMGTDL`) and MODIS 1km (`MCD14ML`) are ingested.
   - Confidence filtering: VIIRS detections require `nominal` or `high` confidence; MODIS detections require `confidence >= 50`.
   - Static industrial flare removal: Pixels with fire occurrences on >25 distinct days within a calendar year are classified as persistent industrial/anthropogenic non-vegetative thermal anomalies and discarded.
   - Non-vegetative land-cover masking: Any detection falling on permanent water bodies, urban built-up, bare soil, or non-vegetated surfaces according to ESA WorldCover is dropped.
   - Resumable ingestion: FIRMS Area API downloads are partitioned into chunked date windows (10-day slices) with exponential backoff and rate-limit handling, storing raw chunks under `data/raw/firms/` with checksums in `data/MANIFEST.json`.

2. **Weather & Climate**:
   - Primary: ERA5-Land Daily via Google Earth Engine (`ECMWF/ERA5_LAND/DAILY_AGGR`).
   - Forecast: Open-Meteo Weather Forecast API (free, hourly/daily 1-7 day forecast without API key) used for operational near-real-time and next 1-3 day risk prediction.
   - Derived Fire Weather indices: Days since last rain (threshold > 2.5 mm), 7/14/30-day rolling precipitation, rolling maximum temperature, Vapor Pressure Deficit (VPD), and Keetch-Byram / Nesterov style drought dryness index.

3. **Vegetation & Topography**:
   - Topography: SRTM 30m / Copernicus DEM aggregated to 1 km resolution (elevation, slope, aspect, terrain roughness).
   - Fuel & Dryness: MODIS 16-day NDVI (`MOD13Q1`) and Sentinel-2 L2A Harmonized surface reflectance (NDVI, NBR, NDWI) processed server-side in GEE; NDVI multi-year anomaly computed relative to cell baseline.
   - Land Cover: ESA WorldCover (10m) aggregated to 1 km forest fraction and dominant vegetation type.

---

## 3. Modeling & Validation
1. **Target Formulation**:
   - Binary classification: Positive label ($y=1$) if at least one filtered FIRMS active fire detection falls within the 1 km grid cell during the prediction horizon (default: $t+1$ day, configurable to $t+3$ or $t+7$).
   - Negative sampling: Due to extreme class imbalance (fires occur in <0.05% of cell-days across the year), negative samples for training are drawn via stratified spatial-temporal negative sampling from the same season/region (ratio 1:10 positive:negative for training efficiency).
   - **Evaluation remains on the natural, unsampled distribution** to ensure metrics (PR-AUC, Brier score, calibration curve) reflect true field performance.

2. **Leakage Prevention**:
   - All rolling windows, lags, and rolling maximums are strictly right-closed to $t-1$ (or earlier).
   - Validation split is strictly chronological:
     - Train: 2018-01-01 to 2022-12-31
     - Validation & Calibration: 2023-01-01 to 2023-12-31
     - Out-of-time Test: 2024-01-01 to Present
   - Spatial Block Cross-Validation: Evaluated by holding out entire administrative districts (e.g., Wayanad, Idukki, Nilgiris, Pune) to ensure the model generalizes across diverse topographies and microclimates.

3. **Probability Calibration**:
   - Raw model margins are calibrated using Isotonic Regression and Platt scaling evaluated via Brier Score and reliability diagrams, ensuring predicted risks represent calibrated probabilities.

---

## 4. Backend & API Service
1. **Storage & Fallback**:
   - SQLite / GeoPackage is provided out-of-the-box for seamless local execution and testing without needing an external database setup.
   - PostgreSQL with PostGIS is fully supported via SQLAlchemy/GeoAlchemy2 for containerized deployment in `docker-compose.yml`.

2. **Alerting System**:
   - Multi-tier thresholds:
     - `Medium`: Risk $\ge 0.40$
     - `High`: Risk $\ge 0.65$
     - `Extreme`: Risk $\ge 0.85$
   - Hysteresis & cooldown: 24-hour minimum interval per district/cell to avoid notification storms.
   - Operational safety: `ALERT_DRY_RUN=true` is the default. Real alerts are dispatched only to explicitly configured channels (Email SMTP, Telegram, Webhook) and never to public emergency services.

---

## 5. Frontend Dashboard
1. **Framework Selection**:
   - Built with **React (Vite) + Leaflet** (with a Streamlit companion fallback if desired).
   - Justification: A React + Leaflet architecture allows fluid client-side rendering of thousands of grid cells, smooth layer toggling, responsive inspection panels, animated date scrubbing, and rich SHAP waterfall visuals without server re-run bottlenecks.
