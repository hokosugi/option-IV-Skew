from __future__ import annotations

import logging
from datetime import date, datetime, timezone

from .alerts import AlertMetrics, classify_signal_strength
from .config import load_settings
from .filters import filter_candidates
from .indicators import compute_ranking_score, pct_change, snapshot_yields
from .logging_utils import configure_logging
from .models import DailyRankingRecord, OptionSnapshot, connect_db, initialize_database
from .repository import fetch_latest_candidates, fetch_previous_snapshot, replace_daily_rankings
from .sheets import GoogleSheetsClient

logger = logging.getLogger(__name__)


def _row_to_snapshot(row) -> OptionSnapshot:
    return OptionSnapshot(
        timestamp_utc=datetime.fromisoformat(row["timestamp_utc"]),
        symbol=row["symbol"],
        option_symbol=row["option_symbol"],
        expiration_date=date.fromisoformat(row["expiration_date"]),
        strike=row["strike"],
        option_type=row["option_type"],
        dte=row["dte"],
        underlying_price=row["underlying_price"],
        bid=row["bid"],
        ask=row["ask"],
        last=row["last"],
        mid_price=row["mid_price"],
        spread=row["spread"],
        spread_ratio=row["spread_ratio"],
        volume=row["volume"],
        open_interest=row["open_interest"],
        implied_volatility=row["implied_volatility"],
        delta=row["delta"],
        gamma=row["gamma"],
        theta=row["theta"],
        vega=row["vega"],
        skew_rr=row["skew_rr"],
        skew_atm=row["skew_atm"],
        skew_selected=row["skew_selected"],
        skew_method=row["skew_method"],
        skew_change_abs=row["skew_change_abs"],
        skew_change_pct=row["skew_change_pct"],
        skew_zscore=row["skew_zscore"],
        source_name=row["source_name"],
    )


def run_ranking(config_path: str = "config.yaml", dotenv_path: str = ".env") -> list[DailyRankingRecord]:
    settings = load_settings(config_path, dotenv_path)
    configure_logging()
    conn = connect_db(settings.database_path)
    initialize_database(conn)

    as_of_date = datetime.now(timezone.utc).date()
    raw_rows = fetch_latest_candidates(conn, as_of_date)
    snapshots = [_row_to_snapshot(row) for row in raw_rows]
    candidates = filter_candidates(snapshots, settings)

    rankings: list[DailyRankingRecord] = []
    for snapshot in candidates:
        yields = snapshot_yields(snapshot)
        prev_row = fetch_previous_snapshot(conn, snapshot.option_symbol, snapshot.timestamp_utc)
        iv_change_pct = pct_change(
            snapshot.implied_volatility,
            prev_row["implied_volatility"] if prev_row else None,
        )
        metrics = AlertMetrics(
            iv_change_vs_prev_pct=iv_change_pct,
            iv_change_vs_day_open_pct=None,
            iv_zscore=None,
            skew_selected=snapshot.skew_selected,
            skew_change_abs=snapshot.skew_change_abs,
            skew_change_pct=snapshot.skew_change_pct,
            skew_zscore=snapshot.skew_zscore,
            skew_method=snapshot.skew_method,
            earnings_date=None,
        )
        signal_strength = classify_signal_strength(snapshot, metrics, settings)
        rank_value, skew_component = compute_ranking_score(
            snapshot=snapshot,
            annualized_yield_strike_value=yields["annualized_yield_strike"],
            iv_change_pct=iv_change_pct,
            settings=settings,
        )
        rankings.append(
            DailyRankingRecord(
                ranking_date=as_of_date,
                symbol=snapshot.symbol,
                option_symbol=snapshot.option_symbol,
                expiration_date=snapshot.expiration_date,
                strike=snapshot.strike,
                dte=snapshot.dte,
                delta=snapshot.delta,
                implied_volatility=snapshot.implied_volatility,
                mid_price=snapshot.mid_price,
                annualized_yield_strike=yields["annualized_yield_strike"],
                annualized_yield_underlying=yields["annualized_yield_underlying"],
                spread_ratio=snapshot.spread_ratio,
                open_interest=snapshot.open_interest,
                volume=snapshot.volume,
                skew_selected=snapshot.skew_selected,
                skew_rank_component=skew_component,
                signal_strength=signal_strength,
                rank_value=rank_value,
            )
        )

    rankings.sort(key=lambda record: record.rank_value, reverse=True)
    replace_daily_rankings(conn, as_of_date, rankings)

    sheets_client = GoogleSheetsClient(
        service_account_json=settings.google_service_account_json,
        sheet_id=settings.google_sheet_id,
    )
    try:
        sheets_client.write_daily_ranking(rankings)
    except Exception as exc:  # pragma: no cover
        logger.error("Failed to write Daily Ranking: %s", exc)
    logger.info("Ranking run stored %s rows", len(rankings))
    return rankings


if __name__ == "__main__":
    run_ranking()
