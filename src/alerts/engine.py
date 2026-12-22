"""Alert Evaluation Engine with Hysteresis and Channel Dispatch.

Evaluates predicted cell risk against tiered thresholds per district,
enforces 24-hour hysteresis cooldown to suppress alert fatigue, records history in the DB,
and dispatches notifications across configured channels.
"""

from __future__ import annotations

import datetime
import json
import logging
from typing import Any, Dict, List, Optional
import pandas as pd

from src.api.db import get_db_connection
from src.alerts.channels import (
    NotificationChannel,
    DryRunLoggingChannel,
    EmailChannel,
    TelegramChannel,
    WebhookChannel
)
from src.config import RegionSettings, env_settings

logger = logging.getLogger(__name__)


class AlertEngine:
    """Evaluates risk tables and coordinates multi-channel alert dispatching."""

    def __init__(
        self,
        region_config: RegionSettings,
        channels: Optional[List[NotificationChannel]] = None,
        dry_run: Optional[bool] = None
    ):
        self.config = region_config
        self.dry_run = dry_run if dry_run is not None else env_settings.alert_dry_run
        self.thresholds = region_config.alert_thresholds
        self.channels: List[NotificationChannel] = []

        # Always attach safe dry-run logging channel
        self.channels.append(DryRunLoggingChannel())

        if not self.dry_run:
            logger.info("AlertEngine: Live dispatching enabled. Attaching configured external channels.")
            if env_settings.alert_notification_email:
                self.channels.append(EmailChannel())
            if env_settings.telegram_bot_token and env_settings.telegram_chat_id:
                self.channels.append(TelegramChannel())
            if env_settings.webhook_url:
                self.channels.append(WebhookChannel())
        else:
            logger.info("AlertEngine running in DRY-RUN mode. External notifications are suppressed.")

        if channels:
            self.channels.extend(channels)

    def is_in_cooldown(self, district: str, alert_level: str) -> bool:
        """Check if an alert for this district was triggered recently (within hysteresis_hours)."""
        conn = get_db_connection()
        cur = conn.cursor()
        
        cur.execute("""
            SELECT triggered_at, alert_level FROM alert_history
            WHERE region_id = ? AND district = ?
            ORDER BY triggered_at DESC LIMIT 1
        """, (self.config.id, district))
        
        row = cur.fetchone()
        conn.close()

        if not row:
            return False

        last_time_str = row["triggered_at"]
        last_level = row["alert_level"]
        
        try:
            last_time = datetime.datetime.fromisoformat(last_time_str)
            now = datetime.datetime.now()
            hours_elapsed = (now - last_time).total_seconds() / 3600.0

            # Level severity hierarchy
            severity = {"medium": 1, "high": 2, "extreme": 3}
            new_sev = severity.get(alert_level.lower(), 1)
            old_sev = severity.get(last_level.lower(), 1)

            # If severity increased, break cooldown to warn of escalating danger
            if new_sev > old_sev:
                return False

            if hours_elapsed < self.thresholds.hysteresis_hours:
                logger.info(
                    "District %s is in cooldown (%.1f h < %d h). Suppressing duplicate %s alert.",
                    district, hours_elapsed, self.thresholds.hysteresis_hours, alert_level
                )
                return True
        except Exception as e:
            logger.warning("Error parsing alert history timestamp: %s", e)

        return False

    def evaluate_predictions(self, scored_df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Evaluate a scored predictions DataFrame and dispatch alerts for elevated risk districts."""
        if scored_df.empty or "risk_score" not in scored_df.columns:
            return []

        triggered_alerts: List[Dict[str, Any]] = []

        for district, group in scored_df.groupby("district"):
            max_risk = float(group["risk_score"].max())
            extreme_cells = int((group["risk_score"] >= self.thresholds.extreme).sum())
            high_cells = int((group["risk_score"] >= self.thresholds.high).sum())
            med_cells = int((group["risk_score"] >= self.thresholds.medium).sum())

            alert_level = None
            cell_count = 0
            if max_risk >= self.thresholds.extreme and extreme_cells > 0:
                alert_level = "EXTREME"
                cell_count = extreme_cells
            elif max_risk >= self.thresholds.high and high_cells > 0:
                alert_level = "HIGH"
                cell_count = high_cells
            elif max_risk >= self.thresholds.medium and med_cells > 0:
                alert_level = "MEDIUM"
                cell_count = med_cells

            if not alert_level:
                continue

            # Check hysteresis cooldown
            if self.is_in_cooldown(district, alert_level):
                continue

            now_iso = datetime.datetime.now().isoformat()
            payload = {
                "region_id": self.config.id,
                "district": district,
                "alert_level": alert_level,
                "max_risk": round(max_risk, 4),
                "cell_count": cell_count,
                "triggered_at": now_iso,
                "notification_status": "DRY_RUN_LOGGED" if self.dry_run else "DISPATCHED",
                "channels": [ch.name for ch in self.channels]
            }

            # Dispatch to channels
            for ch in self.channels:
                try:
                    ch.send_alert(payload)
                except Exception as e:
                    logger.error("Channel %s error: %s", ch.name, e)

            # Record in SQLite/PostGIS database
            self.record_alert_in_db(payload)
            triggered_alerts.append(payload)

        return triggered_alerts

    def record_alert_in_db(self, payload: Dict[str, Any]):
        """Persist alert event to alert_history table."""
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO alert_history (
                region_id, district, alert_level, max_risk, cell_count,
                triggered_at, notification_status, channels_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            payload["region_id"],
            payload["district"],
            payload["alert_level"],
            payload["max_risk"],
            payload["cell_count"],
            payload["triggered_at"],
            payload["notification_status"],
            json.dumps(payload["channels"])
        ))
        conn.commit()
        conn.close()
