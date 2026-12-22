"""Tests for feature engineering functions: RH, VPD, Nesterov Index, and rolling aggregates."""

import numpy as np
import pandas as pd
import pytest
from src.features.weather import (
    compute_relative_humidity,
    compute_vapor_pressure_deficit,
    compute_nesterov_index_series,
    compute_days_since_rain_series,
    compute_rolling_weather_features
)


def test_relative_humidity_and_vpd():
    """Verify physical consistency of RH and VPD formulas."""
    temp = pd.Series([30.0, 30.0, 20.0])
    dewpoint = pd.Series([20.0, 30.0, 10.0])

    rh = compute_relative_humidity(temp, dewpoint)
    # When temp == dewpoint, RH should be 100%
    assert round(rh.iloc[1], 1) == 100.0
    # When temp > dewpoint, RH must be < 100%
    assert rh.iloc[0] < 100.0 and rh.iloc[0] > 40.0

    vpd = compute_vapor_pressure_deficit(temp, rh)
    # At 100% RH, VPD should be ~0.0 kPa
    assert vpd.iloc[1] == pytest.approx(0.0, abs=0.05)
    # At lower RH, VPD should be positive
    assert vpd.iloc[0] > 1.0


def test_nesterov_index_rain_reset():
    """Verify Nesterov Index accumulates on dry days and strictly resets when rain > 2.5 mm."""
    temp = np.array([32.0, 33.0, 34.0, 35.0, 30.0, 32.0])
    dewpoint = np.array([18.0, 17.0, 16.0, 15.0, 22.0, 18.0])
    # Day 4 has 10.0 mm of rain (exceeds 2.5 mm threshold)
    precip = np.array([0.0, 0.0, 1.0, 10.0, 0.0, 0.0])

    nesterov = compute_nesterov_index_series(temp, dewpoint, precip)

    # Days 0, 1, 2 should monotonically accumulate drought index
    assert nesterov[0] > 0
    assert nesterov[1] > nesterov[0]
    assert nesterov[2] > nesterov[1]

    # Day 3 had 10mm rain -> Nesterov Index must reset to 0!
    assert nesterov[3] == 0.0

    # Day 4 is dry again -> begins fresh accumulation
    assert nesterov[4] > 0.0


def test_days_since_rain():
    """Verify consecutive dry days count resets on rainfall > 2.5 mm."""
    precip = np.array([0.0, 0.0, 0.5, 3.5, 0.0, 1.2])
    days_since = compute_days_since_rain_series(precip, rain_threshold=2.5)

    assert days_since[0] == 1
    assert days_since[1] == 2
    assert days_since[2] == 3
    # Reset on rain > 2.5mm
    assert days_since[3] == 0
    assert days_since[4] == 1
    assert days_since[5] == 2
