from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path


OPTION_SNAPSHOTS_DDL = """
CREATE TABLE IF NOT EXISTS option_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    symbol TEXT NOT NULL,
    option_symbol TEXT NOT NULL,
    expiration_date TEXT NOT NULL,
    strike REAL NOT NULL,
    option_type TEXT NOT NULL,
    dte INTEGER NOT NULL,
    underlying_price REAL NOT NULL,
    bid REAL NOT NULL,
    ask REAL NOT NULL,
    last REAL,
    mid_price REAL NOT NULL,
    spread REAL NOT NULL,
    spread_ratio REAL NOT NULL,
    volume INTEGER,
    open_interest INTEGER,
    implied_volatility REAL NOT NULL,
    delta REAL,
    gamma REAL,
    theta REAL,
    vega REAL,
    skew_rr REAL,
    skew_atm REAL,
    skew_selected REAL,
    skew_method TEXT,
    skew_change_abs REAL,
    skew_change_pct REAL,
    skew_zscore REAL,
    source_name TEXT NOT NULL
);
"""

ALERTS_DDL = """
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at_utc TEXT NOT NULL,
    symbol TEXT NOT NULL,
    option_symbol TEXT NOT NULL,
    alert_type TEXT NOT NULL,
    iv_now REAL NOT NULL,
    iv_prev REAL,
    iv_change_pct REAL,
    iv_day_open_change_pct REAL,
    iv_zscore REAL,
    skew_selected REAL,
    skew_change_abs REAL,
    skew_zscore REAL,
    signal_strength TEXT,
    reason_label TEXT NOT NULL,
    notification_status TEXT NOT NULL,
    dedupe_key TEXT NOT NULL UNIQUE
);
"""

DAILY_RANKINGS_DDL = """
CREATE TABLE IF NOT EXISTS daily_rankings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ranking_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    option_symbol TEXT NOT NULL,
    expiration_date TEXT NOT NULL,
    strike REAL NOT NULL,
    dte INTEGER NOT NULL,
    delta REAL,
    implied_volatility REAL NOT NULL,
    mid_price REAL NOT NULL,
    annualized_yield_strike REAL NOT NULL,
    annualized_yield_underlying REAL NOT NULL,
    spread_ratio REAL NOT NULL,
    open_interest INTEGER,
    volume INTEGER,
    skew_selected REAL,
    skew_rank_component REAL,
    signal_strength TEXT,
    rank_value REAL NOT NULL
);
"""

EARNINGS_CALENDAR_DDL = """
CREATE TABLE IF NOT EXISTS earnings_calendar (
    symbol TEXT PRIMARY KEY,
    earnings_date TEXT NOT NULL,
    source TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL
);
"""

MIGRATIONS = {
    "option_snapshots": {
        "skew_rr": "REAL",
        "skew_atm": "REAL",
        "skew_selected": "REAL",
        "skew_method": "TEXT",
        "skew_change_abs": "REAL",
        "skew_change_pct": "REAL",
        "skew_zscore": "REAL",
    },
    "alerts": {
        "skew_selected": "REAL",
        "skew_change_abs": "REAL",
        "skew_zscore": "REAL",
        "signal_strength": "TEXT",
    },
    "daily_rankings": {
        "skew_selected": "REAL",
        "skew_rank_component": "REAL",
        "signal_strength": "TEXT",
    },
}


@dataclass
class OptionSnapshot:
    timestamp_utc: datetime
    symbol: str
    option_symbol: str
    expiration_date: date
    strike: float
    option_type: str
    dte: int
    underlying_price: float
    bid: float
    ask: float
    last: float | None
    mid_price: float
    spread: float
    spread_ratio: float
    volume: int | None
    open_interest: int | None
    implied_volatility: float
    delta: float | None
    gamma: float | None = None
    theta: float | None = None
    vega: float | None = None
    skew_rr: float | None = None
    skew_atm: float | None = None
    skew_selected: float | None = None
    skew_method: str | None = None
    skew_change_abs: float | None = None
    skew_change_pct: float | None = None
    skew_zscore: float | None = None
    source_name: str = "sample"


@dataclass
class AlertRecord:
    created_at_utc: datetime
    symbol: str
    option_symbol: str
    alert_type: str
    iv_now: float
    iv_prev: float | None
    iv_change_pct: float | None
    iv_day_open_change_pct: float | None
    iv_zscore: float | None
    skew_selected: float | None
    skew_change_abs: float | None
    skew_zscore: float | None
    signal_strength: str | None
    reason_label: str
    notification_status: str
    dedupe_key: str


@dataclass
class DailyRankingRecord:
    ranking_date: date
    symbol: str
    option_symbol: str
    expiration_date: date
    strike: float
    dte: int
    delta: float | None
    implied_volatility: float
    mid_price: float
    annualized_yield_strike: float
    annualized_yield_underlying: float
    spread_ratio: float
    open_interest: int | None
    volume: int | None
    skew_selected: float | None
    skew_rank_component: float | None
    signal_strength: str | None
    rank_value: float


def connect_db(database_path: Path) -> sqlite3.Connection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database(conn: sqlite3.Connection) -> None:
    conn.execute(OPTION_SNAPSHOTS_DDL)
    conn.execute(ALERTS_DDL)
    conn.execute(DAILY_RANKINGS_DDL)
    conn.execute(EARNINGS_CALENDAR_DDL)
    migrate_database(conn)
    conn.commit()


def migrate_database(conn: sqlite3.Connection) -> None:
    for table_name, columns in MIGRATIONS.items():
        existing = get_table_columns(conn, table_name)
        for column_name, column_type in columns.items():
            if column_name not in existing:
                try:
                    conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
                except sqlite3.OperationalError as exc:
                    if "duplicate column name" not in str(exc).lower():
                        raise


def get_table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row["name"] for row in rows}
