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
    conn.commit()
