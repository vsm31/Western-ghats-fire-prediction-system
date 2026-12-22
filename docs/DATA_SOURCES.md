# Data Sources Specification: Western Ghats Forest Fire System

All data sources utilized in this platform are publicly available, free for research and operational forecasting, and specifically scoped to the Western Ghats ecoregion boundary.

---

## 1. Fire Detections (Ground Truth Proxy)

### NASA FIRMS (Fire Information for Resource Management System)
- **Instruments**:
  - **VIIRS 375m**: Suomi-NPP (`VNP14IMGT`) and NOAA-20 (`VJ114IMGTDL`), nominal spatial resolution 375 m at nadir.
  - **MODIS 1km**: Terra and Aqua (`MCD14ML`), nominal spatial resolution 1 km.
- **Coverage Period**: 2018 to present.
- **Access Protocol**:
  - NASA FIRMS Area API (`https://firms.modaps.eosdis.nasa.gov/api/area/csv/`) using `FIRMS_MAP_KEY`.
  - Country/Archive bulk downloads for historical backfilling.
- **Filtering Rules**:
  - VIIRS: Confidence in `['nominal', 'high']`.
  - MODIS: `confidence >= 50`.
  - Spatial filter: Clipped strictly to Western Ghats ecoregion boundary.
  - Land cover filter: Removal of detections on non-vegetated/urban surfaces using ESA WorldCover.
  - Static industrial filter: Discard cells with anomalies on >25 days/year.

### Optional Ground Truth: State Forest Department Incident Records
- Format: CSV (`date`, `latitude`, `longitude`, `area_ha`, `cause`, `beat_name`).
- Processing: Spatial join with Western Ghats grid to replace satellite detection proxy with validated field observations.

---

## 2. Weather & Climate Features

### ERA5-Land Daily Aggregated (Copernicus / ECMWF via Earth Engine)
- **Asset ID**: `ECMWF/ERA5_LAND/DAILY_AGGR`
- **Spatial Resolution**: ~9 km (0.1°), interpolated/resampled to 1 km.
- **Parameters**:
  - `temperature_2m`: Mean, min, and max daily 2 m air temperature (°C).
  - `dewpoint_temperature_2m`: 2 m dewpoint temperature (°C).
  - `total_precipitation_sum`: Daily accumulated rainfall (mm).
  - `u_component_of_wind_10m`, `v_component_of_wind_10m`: Wind vector components, derived wind speed ($m/s$).
  - `surface_solar_radiation_downwards_sum`: Daily solar insolation ($J/m^2$).
  - `volumetric_soil_water_layer_1`: Surface layer (0–7 cm) soil moisture ($m^3/m^3$).
  - `total_evaporation_sum`: Evaporation ($m$).
- **Engineered Metrics**:
  - Relative Humidity ($RH$): Derived via Clausius-Clapeyron relation.
  - Vapor Pressure Deficit ($VPD$): Saturation vapor pressure minus actual vapor pressure ($kPa$).
  - Days since rain $> 2.5\text{ mm}$ (drought duration).
  - Rolling precipitation sums: 7, 14, and 30-day cumulative rainfall.
  - Rolling maximum temperature (7-day max).
  - Keetch-Byram Drought Index (KBDI) / Nesterov Index proxy.

### Near-Real-Time & Forecast: Open-Meteo API
- **Endpoint**: Free hourly/daily numerical weather forecasts (ECMWF / GFS blends) for real-time inference across 1 to 7 day horizons.

---

## 3. Vegetation & Fuel Dynamics

### MODIS Vegetation Indices (MOD13Q1)
- **Asset ID**: `MODIS/061/MOD13Q1`
- **Cadence**: 16-day composite at 250 m.
- **Bands**: `NDVI` (Normalized Difference Vegetation Index), `EVI` (Enhanced Vegetation Index).
- **Derived**: Multi-year cell baseline anomaly ($NDVI - \mu_{NDVI}$).

### Sentinel-2 MSI Surface Reflectance
- **Asset ID**: `COPERNICUS/S2_SR_HARMONIZED`
- **Cadence**: 5-day revisit at 10–20 m (cloud-masked using SCL band and aggregated to 250 m).
- **Bands**:
  - $NDVI = (B8 - B4) / (B8 + B4)$
  - $NBR = (B8 - B12) / (B8 + B12)$ (Normalized Burn Ratio)
  - $NDMI = (B8 - B11) / (B8 + B11)$ (Moisture Index)

### Land Cover: ESA WorldCover 10m
- **Asset ID**: `ESA/WorldCover/v100` (2020) & `ESA/WorldCover/v200` (2021).
- **Features**: Tree cover fraction, shrubland fraction, grassland fraction, cropland fraction, built-up fraction.

### Tree Cover & Loss: Hansen Global Forest Change
- **Asset ID**: `UMD/hansen/global_forest_change_2024_v1_12`
- **Features**: Canopy tree cover percentage, cumulative tree cover loss.

---

## 4. Topography & Terrain

### NASA SRTM Digital Elevation 30m / Copernicus GLO-30 DEM
- **Asset ID**: `USGS/SRTMGL1_003` or `COPERNICUS/DEM/GLO30`
- **Derived Features**:
  - `elevation`: Elevation in meters above sea level.
  - `slope`: Terrain slope in degrees ($0^\circ - 90^\circ$).
  - `aspect`: Solar aspect orientation ($0^\circ - 360^\circ$), transformed to Northness $\cos(\theta)$ and Eastness $\sin(\theta)$.
  - `topographic_roughness_index`: Standard deviation of elevation in neighborhood.

---

## 5. Human & Infrastructure Factors

### OpenStreetMap & WorldPop
- **Road Network**: Distance to nearest primary/secondary/tertiary road (km).
- **Settlement Proximity**: Distance to nearest settlement or village boundary (km).
- **Population Density**: WorldPop Global 1 km population estimates (`WorldPop/GP/100m/pop`).
- **Protected Areas**: World Database on Protected Areas (WDPA) boundaries for National Parks, Wildlife Sanctuaries, and Tiger Reserves.
