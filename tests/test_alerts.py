"""Tests for Alert Engine, hysteresis logic, and notification channels."""

import datetime
import pytest
import pandas as pd
from src.alerts.engine import AlertEngine
from src.alerts.channels import DryRunLoggingChannel, WebhookChannel
from src.api.db import get_db_connection


def test_dry_run_channel():
    """Verify dry-run logging channel captures alert payload safely."""
    channel = DryRunLoggingChannel()
    payload = {
        "region_id": "western_ghats",
        "district": "Wayanad",
        "alert_level": "EXTREME",
        "max_risk": 0.88,
        "cell_count": 14,
        "triggered_at": datetime.datetime.now().isoformat()
    }
    assert channel.send_alert(payload) is True


def test_alert_engine_evaluation_and_hysteresis(region_config):
    """Verify AlertEngine triggers appropriate tiers and honors hysteresis cooldown."""
    conn = get_db_connection()
    conn.execute("DELETE FROM alert_history")
    conn.commit()
    conn.close()

    engine = AlertEngine(region_config, dry_run=True)

    # Synthetic predictions table
    test_df = pd.DataFrame([
        {"district": "Wayanad", "risk_score": 0.90},  # Extreme (>= 0.85)
        {"district": "Wayanad", "risk_score": 0.72},
        {"district": "Nilgiris", "risk_score": 0.50},  # Medium (>= 0.40)
        {"district": "Pune", "risk_score": 0.20},      # Low (< 0.40, no alert)
    ])

    # First evaluation: Wayanad (EXTREME) and Nilgiris (MEDIUM) should trigger
    alerts = engine.evaluate_predictions(test_df)
    triggered_districts = [a["district"] for a in alerts]

    assert "Wayanad" in triggered_districts
    assert "Nilgiris" in triggered_districts
    assert "Pune" not in triggered_districts

    wayanad_alert = next(a for a in alerts if a["district"] == "Wayanad")
    assert wayanad_alert["alert_level"] == "EXTREME"
    assert wayanad_alert["notification_status"] == "DRY_RUN_LOGGED"

    # Second evaluation immediately after:
    # Wayanad is in cooldown -> should be suppressed by hysteresis!
    repeat_alerts = engine.evaluate_predictions(test_df)
    repeat_districts = [a["district"] for a in repeat_alerts]
    assert "Wayanad" not in repeat_districts, "Hysteresis should have suppressed immediate duplicate alert"
