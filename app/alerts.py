from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone
from urllib.error import URLError
from urllib.request import Request, urlopen

from .config import Settings
from .indicators import pct_change
from .models import AlertRecord, OptionSnapshot
from .repository import alert_exists

logger = logging.getLogger(__name__)


@dataclass
class AlertMetrics:
    iv_change_vs_prev_pct: float | None
    iv_change_vs_day_open_pct: float | None
    iv_zscore: float | None
    earnings_date: date | None
    market_wide_triggered: bool = False


def determine_reason_label(
    snapshot: OptionSnapshot,
    metrics: AlertMetrics,
    settings: Settings,
) -> str:
    if snapshot.spread_ratio > settings.spread_max_ratio or (snapshot.open_interest or 0) < settings.min_open_interest:
        return "poor_liquidity"
    if metrics.earnings_date:
        business_days = (metrics.earnings_date - snapshot.timestamp_utc.date()).days
        if business_days <= settings.earnings_near_business_days:
            return "earnings_near"
    if metrics.market_wide_triggered:
        return "market_wide_move"
    if metrics.iv_change_vs_prev_pct and metrics.iv_zscore:
        return "isolated_move"
    return "unexplained"


def should_trigger_alert(metrics: AlertMetrics, settings: Settings) -> bool:
    rule_prev = (
        metrics.iv_change_vs_prev_pct is not None
        and metrics.iv_change_vs_prev_pct >= settings.iv_change_threshold_pct
    )
    rule_day_open = (
        metrics.iv_change_vs_day_open_pct is not None
        and metrics.iv_change_vs_day_open_pct >= settings.day_open_change_threshold_pct
    )
    rule_zscore = (
        metrics.iv_zscore is not None and metrics.iv_zscore >= settings.iv_zscore_threshold
    )
    return (rule_prev and rule_zscore) or rule_day_open


def build_alert_record(
    snapshot: OptionSnapshot,
    metrics: AlertMetrics,
    reason_label: str,
) -> AlertRecord:
    trading_day = snapshot.timestamp_utc.date().isoformat()
    dedupe_key = f"{snapshot.option_symbol}:iv_spike:{trading_day}"
    return AlertRecord(
        created_at_utc=datetime.now(timezone.utc),
        symbol=snapshot.symbol,
        option_symbol=snapshot.option_symbol,
        alert_type="iv_spike",
        iv_now=snapshot.implied_volatility,
        iv_prev=_reconstruct_previous_iv(snapshot.implied_volatility, metrics.iv_change_vs_prev_pct),
        iv_change_pct=metrics.iv_change_vs_prev_pct,
        iv_day_open_change_pct=metrics.iv_change_vs_day_open_pct,
        iv_zscore=metrics.iv_zscore,
        reason_label=reason_label,
        notification_status="pending",
        dedupe_key=dedupe_key,
    )


def _reconstruct_previous_iv(iv_now: float, iv_change_pct: float | None) -> float | None:
    if iv_change_pct is None:
        return None
    denominator = 1 + (iv_change_pct / 100)
    if denominator == 0:
        return None
    return iv_now / denominator


def send_slack_alert(
    webhook_url: str | None,
    snapshot: OptionSnapshot,
    metrics: AlertMetrics,
    reason_label: str,
) -> str:
    if not webhook_url:
        logger.info("Slack webhook not configured; skipping send for %s", snapshot.option_symbol)
        return "skipped"

    text = (
        f"IV alert {snapshot.symbol} {snapshot.option_symbol}\n"
        f"expiry={snapshot.expiration_date} strike={snapshot.strike} delta={snapshot.delta}\n"
        f"iv_now={snapshot.implied_volatility:.4f} prev_change={metrics.iv_change_vs_prev_pct} "
        f"day_open_change={metrics.iv_change_vs_day_open_pct} zscore={metrics.iv_zscore}\n"
        f"bid={snapshot.bid} ask={snapshot.ask} mid={snapshot.mid_price} spread_ratio={snapshot.spread_ratio:.3f}\n"
        f"underlying={snapshot.underlying_price} earnings_date={metrics.earnings_date} reason={reason_label}"
    )
    payload = {"text": text}
    try:
        request = Request(
            webhook_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            if getattr(response, "status", 200) >= 400:
                raise URLError("Slack webhook returned error status")
        return "sent"
    except URLError as exc:
        logger.error("Failed to send Slack alert for %s: %s", snapshot.option_symbol, exc)
        return "failed"


def is_duplicate_alert(conn, dedupe_key: str) -> bool:
    return alert_exists(conn, dedupe_key)


def compute_metrics(
    current_iv: float,
    previous_iv: float | None,
    day_open_iv: float | None,
    iv_zscore: float | None,
    earnings_date: date | None,
    market_wide_triggered: bool,
) -> AlertMetrics:
    return AlertMetrics(
        iv_change_vs_prev_pct=pct_change(current_iv, previous_iv),
        iv_change_vs_day_open_pct=pct_change(current_iv, day_open_iv),
        iv_zscore=iv_zscore,
        earnings_date=earnings_date,
        market_wide_triggered=market_wide_triggered,
    )
