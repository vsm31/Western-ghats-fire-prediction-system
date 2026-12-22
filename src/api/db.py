"""Database models and persistence layer for predictions, active fires, and alerts.

Supports SQLite for zero-configuration local development and PostgreSQL/PostGIS for production.
"""

from __future__ import annotations

import datetime
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional
import sqlite3

from src.config import env_settings

logger = logging.getLogger(__name__)

DB_PATH = Path("data/fire_system.db")


def get_db_connection() -> sqlite3.Connection:
    """Return a connection to the local SQLite database with row factory enabled."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create database tables if they do not exist."""
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS risk_predictions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        region_id TEXT NOT NULL,
        cell_id TEXT NOT NULL,
        date TEXT NOT NULL,
        risk_score REAL NOT NULL,
        risk_level TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        district TEXT NOT NULL,
        state TEXT NOT NULL,
        top_factors_json TEXT,
        created_at TEXT NOT NULL,
        UNIQUE(region_id, cell_id, date)
    );
    """)

    cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_risk_region_date ON risk_predictions(region_id, date);
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS active_fires (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        region_id TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        date TEXT NOT NULL,
        confidence TEXT,
        brightness REAL,
        frp REAL,
        source TEXT,
        created_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_fires_region_date ON active_fires(region_id, date);
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS alert_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        region_id TEXT NOT NULL,
        district TEXT NOT NULL,
        alert_level TEXT NOT NULL,
        max_risk REAL NOT NULL,
        cell_count INTEGER NOT NULL,
        triggered_at TEXT NOT NULL,
        notification_status TEXT NOT NULL,
        channels_json TEXT NOT NULL
    );
    """)

    conn.commit()
    conn.close()
    logger.info("Database initialized successfully at %s", DB_PATH)


# Initialize DB on module import
init_db()
