from datetime import date, datetime, timezone

from app.alerts import AlertMetrics, determine_reason_label, should_trigger_alert
from app.config import Settings
from app.models import OptionSnapshot


def make_snapshot() -> OptionSnapshot:
    return OptionSnapshot(
        timestamp_utc=datetime(2026, 3, 25, tzinfo=timezone.utc),
        symbol="AAPL",
        option_symbol="AAPL_20260417P180",
        expiration_date=date(2026, 4, 17),
        strike=180,
        option_type="put",
        dte=23,
        underlying_price=200,
        bid=3.0,
        ask=3.2,
        last=3.1,
        mid_price=3.1,
        spread=0.2,
        spread_ratio=0.0645,
        volume=120,
        open_interest=800,
        implied_volatility=0.30,
        delta=-0.2,
        source_name="sample",
    )


def test_should_trigger_alert_requires_prev_and_zscore() -> None:
    settings = Settings(symbols=["AAPL"])
    metrics = AlertMetrics(
        iv_change_vs_prev_pct=20,
        iv_change_vs_day_open_pct=10,
        iv_zscore=2.5,
        earnings_date=None,
    )
    assert should_trigger_alert(metrics, settings) is True


def test_reason_label_earnings_near() -> None:
    settings = Settings(symbols=["AAPL"])
    metrics = AlertMetrics(
        iv_change_vs_prev_pct=20,
        iv_change_vs_day_open_pct=10,
        iv_zscore=2.5,
        earnings_date=date(2026, 3, 27),
    )
    assert determine_reason_label(make_snapshot(), metrics, settings) == "earnings_near"
