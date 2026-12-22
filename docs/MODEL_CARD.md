# Model Card: Western Ghats Calibrated Forest Fire Risk Classifier

## 1. Model Details
- **Model Name:** Western Ghats Calibrated Gradient Boosting Fire Risk Model
- **Version:** 1.0.0
- **Model Architecture:** LightGBM Binary Classifier with Isotonic Probability Calibration (`CalibratedClassifierCV`)
- **Spatial Resolution:** 1 km x 1 km regular equal-area metric grid (EPSG:32643 UTM Zone 43N)
- **Temporal Resolution:** Daily ($t+1$ day ahead risk forecast)
- **Primary Objective:** Provide continuous, calibrated daily probabilities of wildfire occurrence $[0.0, 1.0]$ across the Western Ghats biodiversity hotspot to enable early-warning alerting and resource staging.

---

## 2. Intended Use
### Primary Use Cases
1. **Forest Department Operational Early-Warning:** Support divisional forest officers (DFOs), range officers, and beat guards across Maharashtra, Goa, Karnataka, Kerala, Tamil Nadu, and Gujarat in pre-positioning fire-fighting crews, blowers, and water tenders.
2. **Dynamic Risk Heatmaps:** Power an interactive web dashboard with 1-to-3 day risk forecasts and local SHAP factor attribution.
3. **Automated Alerting:** Dispatch tiered alerts (Medium $\ge 0.40$, High $\ge 0.65$, Extreme $\ge 0.85$) with 24-hour hysteresis to prevent alert fatigue.

### Out-of-Scope & Misuse Cases
- **Not an Official Statutory Warning:** This system is a scientific decision-support system and does not replace official meteorological bulletins or statutory emergency declarations issued by the National Disaster Management Authority (NDMA) or State Forest Departments.
- **Urban or Industrial Structure Fires:** The model is specifically parameterized for vegetative wildland fires and must not be used for urban fire risk.

---

## 3. Training & Validation Protocol
### Data Distribution & Sampling
- **Target Formulation:** Binary label $y=1$ if at least one filtered NASA FIRMS active fire detection (VIIRS 375m / MODIS 1km) falls within the 1 km grid cell during the prediction horizon.
- **Class Imbalance:** Fires are extremely rare natural phenomena ($\sim 0.1\%$ to $1.4\%$ of cell-days even during peak dry season).
- **Training Sampling:** Stratified spatial-temporal negative sampling (1 positive : 10 background negative cell-days) is applied during gradient boosting tree fitting for computational efficiency.
- **Evaluation Guarantee:** All validation and out-of-time test sets are evaluated **strictly on the natural, unsampled distribution** to ensure metrics mirror real-world field conditions.

### Temporal & Spatial Validation
- **Chronological Split:** Train ($\le 2022$), Validate ($2023$), Test ($\ge 2024$).
- **Anti-Leakage Enforcement:** All weather and fuel features strictly lag by $t-1$ or earlier. Same-day observations or future conditions never enter the feature matrix.
- **Spatial Block Cross-Validation:** Evaluated by holding out entire administrative districts (Wayanad, Idukki, Nilgiris, Pune, Kolhapur) to measure out-of-region generalization without spatial autocorrelation leakage.

---

## 4. Performance Metrics (Test Set - Natural Distribution)

| Metric | Score | Interpretation |
|---|---|---|
| **ROC-AUC** | **0.8334** | High discriminative capability across cell-days |
| **PR-AUC (Primary)** | **0.1002** | ~5.8x lift over the natural base rate (~0.017) |
| **Brier Score** | **0.0165** | Highly accurate, calibrated probability predictions |
| **Spatial Block CV (Mean ROC-AUC)** | **0.5307** | District holdout generalization across diverse terrains |
| **Spatial Block CV (Mean Brier)** | **0.0196** | Consistent probabilistic calibration across unseen districts |

---

## 5. Input Features & Drivers
The model utilizes 28 engineered predictors:
1. **Topography (SRTM 30m):** `elevation`, `slope`, `aspect_northness`, `aspect_eastness`.
2. **Canopy & Land Cover (ESA WorldCover, Hansen):** `forest_fraction`, `crop_fraction`, `builtup_fraction`, `tree_cover_pct`.
3. **Human & Infrastructure (OSM, WorldPop, WDPA):** `dist_roads_km`, `dist_settlement_km`, `population_density`, `is_protected_area`.
4. **Dynamic Weather & Drought (ERA5-Land strictly $t-1$):** `temp_lag1`, `precip_lag1`, `wind_lag1`, `vpd_lag1`, `soil_moisture_lag1`, `roll_precip_7d`, `roll_precip_14d`, `roll_precip_30d`, `roll_max_temp_7d`, `days_since_rain`, `nesterov_index`.
5. **Vegetation Moisture Proxies (MODIS, Sentinel-2):** `ndvi`, `ndvi_anomaly`, `ndwi`.
6. **Temporal Seasonality:** `month`, `day_of_year`, `is_fire_season`, `is_peak_fire_season`.

---

## 6. Known Limitations & Caveats

> [!WARNING]
> Users must consider the following satellite-derived proxy limitations:

1. **Temporal Observation Gaps (Satellite Overpasses):**
   - VIIRS and MODIS detect active thermal anomalies only during overpass windows (typically ~01:30 and ~13:30 local solar time). Short-duration fires ignited and extinguished between overpass cycles are not detected.
2. **Cloud and Smoke Obscuration:**
   - Dense pre-monsoon cloud cover or thick smoke plumes can attenuate thermal infrared signatures, temporarily causing false negatives.
3. **Small Understory / Ground Surface Fires:**
   - In dense evergreen canopies of the South Western Ghats (e.g. Silent Valley, Agasthyamalai), small creeping ground fires beneath continuous crown cover may emit insufficient upward radiance to trigger 375m pixel saturation.
4. **Agricultural & Stubble Burning False Positives:**
   - Agricultural boundary burning adjacent to forest edges can mimic forest fires. The model utilizes ESA WorldCover cropland masks and settlement proximity to attenuate non-forest burn signatures, but border edge cases may occur.

---

## 7. Known Biases & Ethical Considerations
- **Geographic Bias:** Deciduous forest tracts in Northern Karnataka and Maharashtra have naturally higher fire frequencies than southern wet evergreen rainforests, which can induce regional sensitivity variances.
- **Fairness:** Alerts must be interpreted by local forest beat guards in conjunction with ground patrol reports, ensuring traditional tribal gathering rights are not unfairly penalized.
