"""Notification channels for wildfire alerts.

Provides an extensible interface with implementations for:
- Dry-run Logger (Default: safely logs alert payloads without external dispatch)
- Email (SMTP)
- Telegram Bot
- Generic Webhook (HTTP POST)
"""

from __future__ import annotations

import abc
import json
import logging
import smtplib
from email.mime.text import MIMEText
from typing import Any, Dict, Optional
import requests

from src.config import env_settings

logger = logging.getLogger(__name__)


class NotificationChannel(abc.ABC):
    """Abstract base class for notification channels."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Channel identifier name."""
        pass

    @abc.abstractmethod
    def send_alert(self, alert_payload: Dict[str, Any]) -> bool:
        """Send or log an alert notification. Returns True on success."""
        pass


class DryRunLoggingChannel(NotificationChannel):
    """Safe dry-run channel that logs alert dispatches without sending real external messages."""

    @property
    def name(self) -> str:
        return "dry_run_logger"

    def send_alert(self, alert_payload: Dict[str, Any]) -> bool:
        district = alert_payload.get("district", "Unknown")
        level = alert_payload.get("alert_level", "INFO")
        max_risk = alert_payload.get("max_risk", 0.0)
        cells = alert_payload.get("cell_count", 0)
        triggered_at = alert_payload.get("triggered_at", "")

        logger.info(
            "[DRY-RUN ALERT LOG] District: %s | Level: %s | Max Risk: %.2f%% | Cells Affected: %d | Time: %s",
            district, level, max_risk * 100.0, cells, triggered_at
        )
        return True


class EmailChannel(NotificationChannel):
    """Email notification channel via SMTP."""

    def __init__(
        self,
        smtp_host: str = "localhost",
        smtp_port: int = 25,
        recipient_email: Optional[str] = None
    ):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.recipient_email = recipient_email or env_settings.alert_notification_email

    @property
    def name(self) -> str:
        return "email_smtp"

    def send_alert(self, alert_payload: Dict[str, Any]) -> bool:
        if not self.recipient_email:
            logger.warning("EmailChannel: Recipient email is not configured. Skipping.")
            return False

        subject = f"[WILDFIRE ALERT - {alert_payload.get('alert_level')}] District {alert_payload.get('district')}"
        body = (
            f"WILDFIRE RISK EARLY-WARNING ALERT\n"
            f"Region: {alert_payload.get('region_id')}\n"
            f"District: {alert_payload.get('district')}\n"
            f"Alert Level: {alert_payload.get('alert_level')}\n"
            f"Peak Risk Probability: {alert_payload.get('max_risk', 0.0) * 100.0:.1f}%\n"
            f"Affected High-Risk Cells: {alert_payload.get('cell_count')}\n"
            f"Timestamp: {alert_payload.get('triggered_at')}\n\n"
            f"Notice: This is a decision-support notification for configured subscribers only."
        )

        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = "fire-alert-system@western-ghats.local"
        msg["To"] = self.recipient_email

        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as server:
                server.send_message(msg)
            logger.info("Sent email alert to %s", self.recipient_email)
            return True
        except Exception as e:
            logger.warning("Email dispatch failed: %s", e)
            return False


class TelegramChannel(NotificationChannel):
    """Telegram Bot notification channel."""

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None
    ):
        self.bot_token = bot_token or env_settings.telegram_bot_token
        self.chat_id = chat_id or env_settings.telegram_chat_id

    @property
    def name(self) -> str:
        return "telegram"

    def send_alert(self, alert_payload: Dict[str, Any]) -> bool:
        if not self.bot_token or not self.chat_id:
            logger.debug("Telegram credentials not configured. Skipping.")
            return False

        text = (
            f"🔥 *WESTERN GHATS WILDFIRE EARLY WARNING* 🔥\n\n"
            f"📍 *District:* {alert_payload.get('district')}\n"
            f"⚠️ *Level:* {alert_payload.get('alert_level')}\n"
            f"📊 *Peak Risk:* {alert_payload.get('max_risk', 0.0) * 100.0:.1f}%\n"
            f"🌲 *Impacted Cells:* {alert_payload.get('cell_count')}\n"
            f"🕒 *Time:* {alert_payload.get('triggered_at')}"
        )
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            resp = requests.post(url, json={"chat_id": self.chat_id, "text": text, "parse_mode": "Markdown"}, timeout=10)
            return resp.status_code == 200
        except Exception as e:
            logger.warning("Telegram dispatch failed: %s", e)
            return False


class WebhookChannel(NotificationChannel):
    """Generic Webhook HTTP POST channel."""

    def __init__(self, webhook_url: Optional[str] = None):
        self.webhook_url = webhook_url or env_settings.webhook_url

    @property
    def name(self) -> str:
        return "webhook"

    def send_alert(self, alert_payload: Dict[str, Any]) -> bool:
        if not self.webhook_url:
            logger.debug("Webhook URL not configured. Skipping.")
            return False

        try:
            resp = requests.post(self.webhook_url, json=alert_payload, timeout=10)
            return resp.status_code in (200, 201, 202, 204)
        except Exception as e:
            logger.warning("Webhook dispatch failed: %s", e)
            return False
