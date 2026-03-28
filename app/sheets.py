from __future__ import annotations

import logging
import time
from typing import Iterable

from .models import AlertRecord, DailyRankingRecord

logger = logging.getLogger(__name__)

try:
    import gspread
except ImportError:  # pragma: no cover
    gspread = None


class GoogleSheetsClient:
    def __init__(self, service_account_json: str | None, sheet_id: str | None, max_retries: int = 3) -> None:
        self.service_account_json = service_account_json
        self.sheet_id = sheet_id
        self.max_retries = max_retries

    def _open_spreadsheet(self):
        if not self.service_account_json or not self.sheet_id or gspread is None:
            logger.info("Google Sheets is not configured; skipping write")
            return None
        client = gspread.service_account(filename=self.service_account_json)
        return client.open_by_key(self.sheet_id)

    def write_daily_ranking(self, rankings: Iterable[DailyRankingRecord]) -> None:
        spreadsheet = self._open_spreadsheet()
        if spreadsheet is None:
            return
        rows = [[
            "date",
            "symbol",
            "option_symbol",
            "expiration",
            "strike",
            "dte",
            "delta",
            "iv",
            "mid_price",
            "annualized_yield_strike",
            "annualized_yield_underlying",
            "spread_ratio",
            "open_interest",
            "volume",
            "skew_selected",
            "skew_rank_component",
            "signal_strength",
            "score",
        ]]
        for record in rankings:
            rows.append([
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
            ])
        self._retry_update(spreadsheet.worksheet("Daily Ranking"), rows)

    def append_alert_log(self, alert: AlertRecord) -> None:
        spreadsheet = self._open_spreadsheet()
        if spreadsheet is None:
            return
        row = [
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
        ]
        worksheet = spreadsheet.worksheet("Alert Log")
        for attempt in range(1, self.max_retries + 1):
            try:
                worksheet.append_row(row, value_input_option="USER_ENTERED")
                return
            except Exception as exc:  # pragma: no cover
                logger.warning("Alert Log append failed attempt %s/%s: %s", attempt, self.max_retries, exc)
                time.sleep(min(2 ** attempt, 10))
        raise RuntimeError("Failed to append alert log to Google Sheets")

    def _retry_update(self, worksheet, rows: list[list[object]]) -> None:
        for attempt in range(1, self.max_retries + 1):
            try:
                worksheet.clear()
                worksheet.update("A1", rows)
                return
            except Exception as exc:  # pragma: no cover
                logger.warning("Daily Ranking update failed attempt %s/%s: %s", attempt, self.max_retries, exc)
                time.sleep(min(2 ** attempt, 10))
        raise RuntimeError("Failed to write Daily Ranking to Google Sheets")
