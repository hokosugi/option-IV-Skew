from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import datetime, timezone

from .alerts import (
    build_alert_record,
    classify_signal_strength,
    compute_metrics,
    determine_reason_label,
    is_duplicate_alert,
    send_slack_alert,
    should_trigger_alert,
)
from .api_client import OptionsApiClient
from .config import load_settings
from .filters import filter_candidates
from .indicators import compute_selected_skew, compute_skew_change, compute_skew_zscore, zscore
from .logging_utils import configure_logging
from .models import OptionSnapshot, connect_db, initialize_database
from .repository import (
    fetch_day_open_snapshot,
    fetch_earnings_date,
    fetch_previous_group_snapshot,
    fetch_previous_snapshot,
    fetch_recent_iv_series,
    fetch_recent_skew_series,
    insert_alert,
    insert_option_snapshots,
)
from .sheets import GoogleSheetsClient

logger = logging.getLogger(__name__)


def _group_by_symbol_expiration(snapshots: list[OptionSnapshot]) -> dict[tuple[str, object], list[OptionSnapshot]]:
    grouped: dict[tuple[str, object], list[OptionSnapshot]] = defaultdict(list)
    for snapshot in snapshots:
        grouped[(snapshot.symbol, snapshot.expiration_date)].append(snapshot)
    return grouped


def run_monitor(config_path: str = "config.yaml", dotenv_path: str = ".env") -> None:
    settings = load_settings(config_path, dotenv_path)
    configure_logging()
    conn = connect_db(settings.database_path)
    initialize_database(conn)

    api_client = OptionsApiClient(
        base_url=settings.api_base_url,
        api_key=settings.api_key,
        source_name=settings.source_name,
    )
    sheets_client = GoogleSheetsClient(
        service_account_json=settings.google_service_account_json,
        sheet_id=settings.google_sheet_id,
    )

    all_candidates: list[OptionSnapshot] = []
    for symbol in settings.symbols:
        try:
            chain = api_client.fetch_option_chain(symbol)
        except Exception as exc:  # pragma: no cover
            logger.error("Failed to fetch chain for %s: %s", symbol, exc)
            continue

        for (_, _), group in _group_by_symbol_expiration(chain).items():
            skew_selected, skew_method, skew_rr, skew_atm = compute_selected_skew(group, settings)
            prev_group_row = fetch_previous_group_snapshot(conn, symbol, group[0].expiration_date, group[0].timestamp_utc)
            skew_history = fetch_recent_skew_series(conn, symbol, group[0].expiration_date, limit=20)
            skew_change_abs, skew_change_pct = compute_skew_change(
                skew_selected,
                prev_group_row["skew_selected"] if prev_group_row else None,
            )
            skew_z = compute_skew_zscore(
                skew_selected,
                skew_history[:-1] if len(skew_history) > 1 else skew_history,
            )
            for snapshot in group:
                snapshot.skew_rr = skew_rr
                snapshot.skew_atm = skew_atm
                snapshot.skew_selected = skew_selected
                snapshot.skew_method = skew_method
                snapshot.skew_change_abs = skew_change_abs
                snapshot.skew_change_pct = skew_change_pct
                snapshot.skew_zscore = skew_z

        candidates = filter_candidates(chain, settings)
        if not candidates:
            logger.info("No candidates for %s", symbol)
            continue
        insert_option_snapshots(conn, candidates)
        all_candidates.extend(candidates)

    if not all_candidates:
        logger.info("No snapshots persisted, exiting")
        return

    triggered_symbols = Counter()
    per_contract_metrics = {}
    for snapshot in all_candidates:
        prev_row = fetch_previous_snapshot(conn, snapshot.option_symbol, snapshot.timestamp_utc)
        day_open_row = fetch_day_open_snapshot(conn, snapshot.option_symbol, snapshot.timestamp_utc.date())
        history = fetch_recent_iv_series(conn, snapshot.option_symbol, limit=20)
        iv_z = zscore(snapshot.implied_volatility, history[:-1] if len(history) > 1 else history)
        metrics = compute_metrics(
            current_iv=snapshot.implied_volatility,
            previous_iv=prev_row["implied_volatility"] if prev_row else None,
            day_open_iv=day_open_row["implied_volatility"] if day_open_row else None,
            iv_zscore=iv_z,
            skew_selected=snapshot.skew_selected,
            skew_change_abs=snapshot.skew_change_abs,
            skew_change_pct=snapshot.skew_change_pct,
            skew_zscore=snapshot.skew_zscore,
            skew_method=snapshot.skew_method,
            earnings_date=fetch_earnings_date(conn, snapshot.symbol),
            market_wide_triggered=False,
        )
        metrics.signal_strength = classify_signal_strength(snapshot, metrics, settings)
        if metrics.signal_strength:
            triggered_symbols[snapshot.symbol] += 1
        per_contract_metrics[snapshot.option_symbol] = metrics

    market_wide = len(triggered_symbols) >= max(1, int(len(settings.symbols) * settings.market_wide_ratio_threshold))
    for snapshot in all_candidates:
        metrics = per_contract_metrics[snapshot.option_symbol]
        metrics.market_wide_triggered = market_wide
        if not should_trigger_alert(metrics, settings):
            continue
        reason_label = determine_reason_label(snapshot, metrics, settings)
        alert = build_alert_record(snapshot, metrics, reason_label)
        if is_duplicate_alert(conn, alert.dedupe_key):
            logger.info("Duplicate alert suppressed for %s", snapshot.option_symbol)
            continue
        status = send_slack_alert(settings.slack_webhook_url, snapshot, metrics, reason_label)
        alert.notification_status = status
        insert_alert(conn, alert)
        try:
            sheets_client.append_alert_log(alert)
        except Exception as exc:  # pragma: no cover
            logger.error("Failed to append Alert Log for %s: %s", snapshot.option_symbol, exc)

    logger.info("Monitor run completed at %s", datetime.now(timezone.utc).isoformat())


if __name__ == "__main__":
    run_monitor()
