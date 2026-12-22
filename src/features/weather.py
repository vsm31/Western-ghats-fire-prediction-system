"""Weather feature engineering and fire danger index calculations.

Computes:
- Relative Humidity from 2m Temperature and Dewpoint (Magnus formula)
- Vapor Pressure Deficit (VPD in kPa)
- Days since last significant rain (> 2.5 mm)
- 7-day, 14-day, and 30-day cumulative precipitation
- 7-day rolling maximum temperature
- Nesterov Fire Weather Dryness Index (accumulates T*(T-Td) on dry days, resets on rain >2.5mm)

STRICT ANTI-LEAKAGE: All rolling windows and lags are computed using strictly past data (t-1).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_relative_humidity(temp_c: pd.Series, dewpoint_c: pd.Series) -> pd.Series:
    """Derive relative humidity (%) from air temperature and dewpoint via Magnus approximation."""
    a, b = 17.27, 237.7
    alpha = (a * dewpoint_c) / (b + dewpoint_c)
    beta = (a * temp_c) / (b + temp_c)
    rh = 100.0 * np.exp(alpha - beta)
    return rh.clip(5.0, 100.0)


def compute_vapor_pressure_deficit(temp_c: pd.Series, rh_pct: pd.Series) -> pd.Series:
    """Compute Vapor Pressure Deficit (VPD, in kPa).
    
    es(T) = 0.61078 * exp((17.27 * T) / (T + 237.3))
    ea = es * (RH / 100)
    VPD = es - ea
    """
    es = 0.61078 * np.exp((17.27 * temp_c) / (temp_c + 237.3))
    ea = es * (rh_pct / 100.0)
    vpd = es - ea
    return vpd.clip(lower=0.0)


def compute_nesterov_index_series(temp_c: np.ndarray, dewpoint_c: np.ndarray, precip_mm: np.ndarray) -> np.ndarray:
    """Calculate the Nesterov Drought Index for a single time series.
    
    Formula: N = sum(T * (T - Td)) for consecutive days where daily precip <= 2.5 mm.
    If daily precip > 2.5 mm, index resets to 0.
    """
    n = len(temp_c)
    nesterov = np.zeros(n, dtype=float)
    accum = 0.0

    for i in range(n):
        t = temp_c[i]
        td = dewpoint_c[i]
        p = precip_mm[i]

        if p > 2.5:
            # Significant rain resets drought index
            accum = 0.0
        else:
            diff = max(0.0, t - td)
            accum += max(0.0, t * diff)

        nesterov[i] = accum

    return nesterov


def compute_days_since_rain_series(precip_mm: np.ndarray, rain_threshold: float = 2.5) -> np.ndarray:
    """Count consecutive days with daily precipitation <= rain_threshold."""
    n = len(precip_mm)
    days_since = np.zeros(n, dtype=int)
    count = 0

    for i in range(n):
        if precip_mm[i] > rain_threshold:
            count = 0
        else:
            count += 1
        days_since[i] = count

    return days_since


def compute_rolling_weather_features(
    df: pd.DataFrame,
    lag_days: int = 1
) -> pd.DataFrame:
    """Calculate rolling lag weather features per cell_id.
    
    CRITICAL ANTI-LEAKAGE ENFORCEMENT:
    Rolling windows are applied to the lagged series (shift(lag_days)), guaranteeing
    that prediction at day t uses observations up to day t - 1 strictly.
    """
    df = df.sort_values(by=["cell_id", "date"]).reset_index(drop=True)

    # If relative humidity or VPD missing, compute them
    if "rel_humidity_pct" not in df.columns and "temp_2m_c" in df.columns and "dewpoint_2m_c" in df.columns:
        df["rel_humidity_pct"] = compute_relative_humidity(df["temp_2m_c"], df["dewpoint_2m_c"])

    if "vpd_kpa" not in df.columns and "temp_2m_c" in df.columns and "rel_humidity_pct" in df.columns:
        df["vpd_kpa"] = compute_vapor_pressure_deficit(df["temp_2m_c"], df["rel_humidity_pct"])

    grouped = df.groupby("cell_id")

    # Shift past observations by lag_days to strictly eliminate same-day data leakage
    df["temp_lag1"] = grouped["temp_2m_c"].shift(lag_days)
    df["precip_lag1"] = grouped["precipitation_mm"].shift(lag_days)
    df["wind_lag1"] = grouped["wind_speed_10m"].shift(lag_days)
    df["vpd_lag1"] = grouped["vpd_kpa"].shift(lag_days)
    df["soil_moisture_lag1"] = grouped["soil_moisture"].shift(lag_days)

    # Rolling precipitation sums based strictly on past days
    df["roll_precip_7d"] = grouped["precip_lag1"].rolling(window=7, min_periods=1).sum().reset_index(level=0, drop=True)
    df["roll_precip_14d"] = grouped["precip_lag1"].rolling(window=14, min_periods=1).sum().reset_index(level=0, drop=True)
    df["roll_precip_30d"] = grouped["precip_lag1"].rolling(window=30, min_periods=1).sum().reset_index(level=0, drop=True)

    # Rolling maximum temperature based on past 7 days
    df["roll_max_temp_7d"] = grouped["temp_lag1"].rolling(window=7, min_periods=1).max().reset_index(level=0, drop=True)

    # Days since last rain and Nesterov dryness index per cell
    days_since_list = []
    nesterov_list = []
    for _, group in df.groupby("cell_id", sort=False):
        p_vals = group["precip_lag1"].fillna(0.0).values
        t_vals = group["temp_lag1"].fillna(25.0).values
        td_vals = group["dewpoint_2m_c"].shift(lag_days).fillna(15.0).values
        days_since_list.append(compute_days_since_rain_series(p_vals, rain_threshold=2.5))
        nesterov_list.append(compute_nesterov_index_series(t_vals, td_vals, p_vals))

    if days_since_list:
        df["days_since_rain"] = np.concatenate(days_since_list)
        df["nesterov_index"] = np.concatenate(nesterov_list)

    return df
