from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import Iterable

from .models import AlertRecord, DailyRankingRecord, OptionSnapshot


def insert_option_snapshots(conn: sqlite3.Connection, snapshots: Iterable[OptionSnapshot]) -> None:
    rows = [
        (
            snapshot.timestamp_utc.isoformat(),
            snapshot.symbol,
            snapshot.option_symbol,
            snapshot.expiration_date.isoformat(),
            snapshot.strike,
            snapshot.option_type,
            snapshot.dte,
            snapshot.underlying_price,
            snapshot.bid,
            snapshot.ask,
            snapshot.last,
            snapshot.mid_price,
            snapshot.spread,
            snapshot.spread_ratio,
            snapshot.volume,
            snapshot.open_interest,
            snapshot.implied_volatility,
            snapshot.delta,
            snapshot.gamma,
            snapshot.theta,
            snapshot.vega,
            snapshot.skew_rr,
            snapshot.skew_atm,
            snapshot.skew_selected,
            snapshot.skew_method,
            snapshot.skew_change_abs,
            snapshot.skew_change_pct,
            snapshot.skew_zscore,
            snapshot.source_name,
        )
        for snapshot in snapshots
    ]
    conn.executemany(
        """
        INSERT INTO option_snapshots (
            timestamp_utc, symbol, option_symbol, expiration_date, strike, option_type, dte,
            underlying_price, bid, ask, last, mid_price, spread, spread_ratio,
            volume, open_interest, implied_volatility, delta, gamma, theta, vega,
            skew_rr, skew_atm, skew_selected, skew_method, skew_change_abs, skew_change_pct,
            skew_zscore, source_name
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()


def fetch_previous_snapshot(conn: sqlite3.Connection, option_symbol: str, before_timestamp: datetime) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT * FROM option_snapshots
        WHERE option_symbol = ? AND timestamp_utc < ?
        ORDER BY timestamp_utc DESC
        LIMIT 1
        """,
        (option_symbol, before_timestamp.isoformat()),
    ).fetchone()


def fetch_day_open_snapshot(conn: sqlite3.Connection, option_symbol: str, trading_day: date) -> sqlite3.Row | None:
    start = datetime.combine(trading_day, datetime.min.time())
    end = start + timedelta(days=1)
    return conn.execute(
        """
        SELECT * FROM option_snapshots
        WHERE option_symbol = ? AND timestamp_utc >= ? AND timestamp_utc < ?
        ORDER BY timestamp_utc ASC
        LIMIT 1
        """,
        (option_symbol, start.isoformat(), end.isoformat()),
    ).fetchone()


def fetch_previous_group_snapshot(
    conn: sqlite3.Connection,
    symbol: str,
    expiration_date: date,
    before_timestamp: datetime,
) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT * FROM option_snapshots
        WHERE symbol = ? AND expiration_date = ? AND timestamp_utc < ? AND skew_selected IS NOT NULL
        ORDER BY timestamp_utc DESC
        LIMIT 1
        """,
        (symbol, expiration_date.isoformat(), before_timestamp.isoformat()),
    ).fetchone()


def fetch_recent_iv_series(conn: sqlite3.Connection, option_symbol: str, limit: int = 20) -> list[float]:
    rows = conn.execute(
        """
        SELECT implied_volatility FROM option_snapshots
        WHERE option_symbol = ?
        ORDER BY timestamp_utc DESC
        LIMIT ?
        """,
        (option_symbol, limit),
    ).fetchall()
    return [row["implied_volatility"] for row in reversed(rows)]


def fetch_recent_skew_series(conn: sqlite3.Connection, symbol: str, expiration_date: date, limit: int = 20) -> list[float]:
    rows = conn.execute(
        """
        SELECT skew_selected FROM option_snapshots
        WHERE symbol = ? AND expiration_date = ? AND skew_selected IS NOT NULL
        GROUP BY timestamp_utc
        ORDER BY timestamp_utc DESC
        LIMIT ?
        """,
        (symbol, expiration_date.isoformat(), limit),
    ).fetchall()
    return [row["skew_selected"] for row in reversed(rows)]


def insert_alert(conn: sqlite3.Connection, alert: AlertRecord) -> None:
    conn.execute(
        """
        INSERT INTO alerts (
            created_at_utc, symbol, option_symbol, alert_type, iv_now, iv_prev, iv_change_pct,
            iv_day_open_change_pct, iv_zscore, skew_selected, skew_change_abs, skew_zscore,
            signal_strength, reason_label, notification_status, dedupe_key
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            alert.created_at_utc.isoformat(),
            alert.symbol,
            alert.option_symbol,
            alert.alert_type,
            alert.iv_now,
            alert.iv_prev,
            alert.iv_change_pct,
            alert.iv_day_open_change_pct,
            alert.iv_zscore,
            alert.skew_selected,
            alert.skew_change_abs,
            alert.skew_zscore,
            alert.signal_strength,
            alert.reason_label,
            alert.notification_status,
            alert.dedupe_key,
        ),
    )
    conn.commit()


def alert_exists(conn: sqlite3.Connection, dedupe_key: str) -> bool:
    row = conn.execute("SELECT 1 FROM alerts WHERE dedupe_key = ? LIMIT 1", (dedupe_key,)).fetchone()
    return row is not None


def replace_daily_rankings(conn: sqlite3.Connection, ranking_date: date, rankings: Iterable[DailyRankingRecord]) -> None:
    conn.execute("DELETE FROM daily_rankings WHERE ranking_date = ?", (ranking_date.isoformat(),))
    conn.executemany(
        """
        INSERT INTO daily_rankings (
            ranking_date, symbol, option_symbol, expiration_date, strike, dte, delta,
            implied_volatility, mid_price, annualized_yield_strike, annualized_yield_underlying,
            spread_ratio, open_interest, volume, skew_selected, skew_rank_component,
            signal_strength, rank_value
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                record.ranking_date.isoformat(),
                record.symbol,
                record.option_symbol,
                record.expiration_date.isoformat(),
                record.strike,
                record.dte,
                record.delta,
                record.implied_volatility,
                record.mid_price,
                record.annualized_yield_strike,
                record.annualized_yield_underlying,
                record.spread_ratio,
                record.open_interest,
                record.volume,
                record.skew_selected,
                record.skew_rank_component,
                record.signal_strength,
                record.rank_value,
            )
            for record in rankings
        ],
    )
    conn.commit()


def fetch_latest_candidates(conn: sqlite3.Connection, as_of_date: date) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT s.*
        FROM option_snapshots s
        INNER JOIN (
            SELECT option_symbol, MAX(timestamp_utc) AS max_timestamp
            FROM option_snapshots
            WHERE date(timestamp_utc) = ?
            GROUP BY option_symbol
        ) latest
        ON s.option_symbol = latest.option_symbol
        AND s.timestamp_utc = latest.max_timestamp
        """,
        (as_of_date.isoformat(),),
    ).fetchall()


def upsert_earnings_date(conn: sqlite3.Connection, symbol: str, earnings_date: date, source: str, updated_at: datetime) -> None:
    conn.execute(
        """
        INSERT INTO earnings_calendar (symbol, earnings_date, source, updated_at_utc)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(symbol) DO UPDATE SET
            earnings_date = excluded.earnings_date,
            source = excluded.source,
            updated_at_utc = excluded.updated_at_utc
        """,
        (symbol, earnings_date.isoformat(), source, updated_at.isoformat()),
    )
    conn.commit()


def fetch_earnings_date(conn: sqlite3.Connection, symbol: str) -> date | None:
    row = conn.execute("SELECT earnings_date FROM earnings_calendar WHERE symbol = ?", (symbol,)).fetchone()
    if not row:
        return None
    return date.fromisoformat(row["earnings_date"])
