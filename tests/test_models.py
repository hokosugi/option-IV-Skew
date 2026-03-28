import sqlite3

from app.models import get_table_columns, initialize_database


def test_sqlite_migration_preserves_existing_table() -> None:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE option_snapshots (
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
        )
        """
    )
    conn.execute(
        "INSERT INTO option_snapshots (timestamp_utc, symbol, option_symbol, expiration_date, strike, option_type, dte, underlying_price, bid, ask, last, mid_price, spread, spread_ratio, volume, open_interest, implied_volatility, delta, gamma, theta, vega, source_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("2026-03-28T00:00:00+00:00", "AAPL", "AAPL_OLD", "2026-04-17", 180, "put", 20, 200, 3, 3.2, 3.1, 3.1, 0.2, 0.06, 10, 100, 0.3, -0.2, None, None, None, "legacy"),
    )
    conn.execute(
        "CREATE TABLE alerts (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at_utc TEXT, symbol TEXT, option_symbol TEXT, alert_type TEXT, iv_now REAL, iv_prev REAL, iv_change_pct REAL, iv_day_open_change_pct REAL, iv_zscore REAL, reason_label TEXT, notification_status TEXT, dedupe_key TEXT UNIQUE)"
    )
    conn.execute(
        "CREATE TABLE daily_rankings (id INTEGER PRIMARY KEY AUTOINCREMENT, ranking_date TEXT, symbol TEXT, option_symbol TEXT, expiration_date TEXT, strike REAL, dte INTEGER, delta REAL, implied_volatility REAL, mid_price REAL, annualized_yield_strike REAL, annualized_yield_underlying REAL, spread_ratio REAL, open_interest INTEGER, volume INTEGER, rank_value REAL)"
    )
    conn.execute(
        "CREATE TABLE earnings_calendar (symbol TEXT PRIMARY KEY, earnings_date TEXT, source TEXT, updated_at_utc TEXT)"
    )

    initialize_database(conn)

    columns = get_table_columns(conn, "option_snapshots")
    assert "skew_selected" in columns
    assert "skew_zscore" in columns
    row = conn.execute("SELECT option_symbol, source_name FROM option_snapshots").fetchone()
    assert row["option_symbol"] == "AAPL_OLD"
