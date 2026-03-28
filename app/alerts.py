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
    skew_selected: float | None
    skew_change_abs: float | None
    skew_change_pct: float | None
    skew_zscore: float | None
    skew_method: str | None
    earnings_date: date | None
    market_wide_triggered: bool = False
    signal_strength: str | None = None


def determine_reason_label(snapshot: OptionSnapshot, metrics: AlertMetrics, settings: Settings) -> str:
    if snapshot.spread_ratio > settings.spread_max_ratio or (snapshot.open_interest or 0) < settings.min_open_interest:
        return "poor_liquidity"
    if metrics.earnings_date:
        business_days = (metrics.earnings_date - snapshot.timestamp_utc.date()).days
        if business_days <= settings.earnings_near_business_days:
            return "earnings_near"
    if metrics.market_wide_triggered:
        return "market_wide_move"
    if metrics.skew_change_abs is not None or metrics.skew_zscore is not None:
        return "isolated_move"
    return "unexplained"


def classify_signal_strength(snapshot: OptionSnapshot, metrics: AlertMetrics, settings: Settings) -> str | None:
    iv_trigger = (
        (metrics.iv_change_vs_prev_pct is not None and metrics.iv_change_vs_prev_pct >= settings.iv_change_threshold_pct)
        or (metrics.iv_change_vs_day_open_pct is not None and metrics.iv_change_vs_day_open_pct >= settings.day_open_change_threshold_pct)
    )
    if not iv_trigger:
        return None

    skew_trigger = (
        (metrics.skew_change_abs is not None and metrics.skew_change_abs >= settings.skew.skew_change_threshold_abs)
        or (metrics.skew_zscore is not None and metrics.skew_zscore >= settings.skew.skew_zscore_threshold)
    )
    if not skew_trigger:
        return "info"

    has_earnings_near = False
    if metrics.earnings_date:
        business_days = (metrics.earnings_date - snapshot.timestamp_utc.date()).days
        has_earnings_near = business_days <= settings.earnings_near_business_days
    if snapshot.spread_ratio <= settings.spread_max_ratio and not has_earnings_near:
        return "strong"
    return "warning"


def should_trigger_alert(metrics: AlertMetrics, settings: Settings) -> bool:
    if metrics.signal_strength == "info":
        return settings.alerts.notify_info
    if metrics.signal_strength == "warning":
        return settings.alerts.notify_warning
    if metrics.signal_strength == "strong":
        return settings.alerts.notify_strong
    return False


def build_alert_record(snapshot: OptionSnapshot, metrics: AlertMetrics, reason_label: str) -> AlertRecord:
    trading_day = snapshot.timestamp_utc.date().isoformat()
    signal = metrics.signal_strength or "info"
    dedupe_key = f"{snapshot.option_symbol}:iv_spike:{signal}:{trading_day}"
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
        skew_selected=metrics.skew_selected,
        skew_change_abs=metrics.skew_change_abs,
        skew_zscore=metrics.skew_zscore,
        signal_strength=metrics.signal_strength,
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


def send_slack_alert(webhook_url: str | None, snapshot: OptionSnapshot, metrics: AlertMetrics, reason_label: str) -> str:
    if not webhook_url:
        logger.info("Slack webhook not configured; skipping send for %s", snapshot.option_symbol)
        return "skipped"

    signal = (metrics.signal_strength or "info").upper()
    if metrics.skew_selected is None:
        skew_line = "Skew: IV-only alert (skew unavailable)"
    else:
        skew_line = (
            f"Skew: {metrics.skew_selected:.4f} "
            f"(delta {metrics.skew_change_abs}, z={metrics.skew_zscore}, method={metrics.skew_method})"
        )
    text = (
        f"[{signal}] {snapshot.symbol} {snapshot.expiration_date} {snapshot.option_symbol}\n"
        f"IV: {snapshot.implied_volatility:.4f} (prev={metrics.iv_change_vs_prev_pct}, day_open={metrics.iv_change_vs_day_open_pct}, z={metrics.iv_zscore})\n"
        f"{skew_line}\n"
        f"Spread: {snapshot.spread_ratio:.2%} bid={snapshot.bid} ask={snapshot.ask} mid={snapshot.mid_price}\n"
        f"DTE: {snapshot.dte} underlying={snapshot.underlying_price} earnings={metrics.earnings_date}\n"
        f"Reason: {reason_label}"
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
    skew_selected: float | None,
    skew_change_abs: float | None,
    skew_change_pct: float | None,
    skew_zscore: float | None,
    skew_method: str | None,
    earnings_date: date | None,
    market_wide_triggered: bool,
) -> AlertMetrics:
    return AlertMetrics(
        iv_change_vs_prev_pct=pct_change(current_iv, previous_iv),
        iv_change_vs_day_open_pct=pct_change(current_iv, day_open_iv),
        iv_zscore=iv_zscore,
        skew_selected=skew_selected,
        skew_change_abs=skew_change_abs,
        skew_change_pct=skew_change_pct,
        skew_zscore=skew_zscore,
        skew_method=skew_method,
        earnings_date=earnings_date,
        market_wide_triggered=market_wide_triggered,
    )
