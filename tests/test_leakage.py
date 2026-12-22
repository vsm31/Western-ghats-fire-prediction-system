"""Anti-leakage verification tests.

CRITICAL REQUIREMENT:
Lag and rolling features must use strictly past data.
Modifying data at date t or in the future (t+1, t+2) MUST have ZERO influence
on the feature representation at date t.
"""

import datetime
import numpy as np
import pandas as pd
import pytest
from src.features.weather import compute_rolling_weather_features


def create_synthetic_time_series(num_days: int = 15) -> pd.DataFrame:
    """Create a multi-day weather series for a single test cell."""
    base_date = datetime.date(2024, 3, 1)
    dates = [base_date + datetime.timedelta(days=i) for i in range(num_days)]
    
    np.random.seed(42)
    df = pd.DataFrame({
        "cell_id": "WG_TEST_001",
        "date": dates,
        "temp_2m_c": [28.0 + i * 0.5 for i in range(num_days)],
        "dewpoint_2m_c": [18.0 - i * 0.2 for i in range(num_days)],
        "precipitation_mm": [0.0 if i != 5 else 8.0 for i in range(num_days)],
        "wind_speed_10m": [3.0 + i * 0.1 for i in range(num_days)],
        "soil_moisture": [0.25 - i * 0.005 for i in range(num_days)],
    })
    return df


def test_strict_temporal_leakage_invariance():
    """Verify that altering day t's or future days' weather has ZERO effect on features at day t."""
    df_baseline = create_synthetic_time_series(num_days=15)
    feats_baseline = compute_rolling_weather_features(df_baseline.copy(), lag_days=1)

    target_day_index = 8
    target_date = df_baseline.iloc[target_day_index]["date"]

    # Create perturbed copy where weather on day t and future days (t, t+1, ...) is drastically altered
    df_perturbed = df_baseline.copy()
    for idx in range(target_day_index, len(df_perturbed)):
        df_perturbed.loc[idx, "temp_2m_c"] = 99.9  # extreme fake heatwave
        df_perturbed.loc[idx, "precipitation_mm"] = 500.0  # extreme fake monsoon deluge
        df_perturbed.loc[idx, "wind_speed_10m"] = 80.0

    feats_perturbed = compute_rolling_weather_features(df_perturbed.copy(), lag_days=1)

    # Feature columns to check
    lag_columns = [
        "temp_lag1",
        "precip_lag1",
        "wind_lag1",
        "roll_precip_7d",
        "roll_precip_14d",
        "roll_max_temp_7d",
        "days_since_rain",
        "nesterov_index"
    ]

    # For day t (target_day_index):
    # Its features must ONLY reflect data up to day t - 1.
    # Therefore, day t's feature values MUST be identical in baseline and perturbed!
    row_baseline = feats_baseline[feats_baseline["date"] == target_date].iloc[0]
    row_perturbed = feats_perturbed[feats_perturbed["date"] == target_date].iloc[0]

    for col in lag_columns:
        b_val = row_baseline[col]
        p_val = row_perturbed[col]
        assert b_val == pytest.approx(p_val, rel=1e-5), (
            f"LEAKAGE DETECTED on {col} at target date {target_date}: "
            f"baseline={b_val}, perturbed={p_val}. Feature used current or future information!"
        )

    # Also verify that for all preceding days (0 to target_day_index - 1), features are identical
    for idx in range(target_day_index):
        d = df_baseline.iloc[idx]["date"]
        b_sub = feats_baseline[feats_baseline["date"] == d].iloc[0]
        p_sub = feats_perturbed[feats_perturbed["date"] == d].iloc[0]
        for col in lag_columns:
            bv = b_sub[col]
            pv = p_sub[col]
            if pd.isna(bv) and pd.isna(pv):
                continue
            assert bv == pytest.approx(pv, rel=1e-5)
