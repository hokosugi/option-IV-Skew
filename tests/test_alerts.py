from datetime import date, datetime, timezone

from app.alerts import AlertMetrics, classify_signal_strength, determine_reason_label
from app.config import Settings
from app.models import OptionSnapshot


def make_snapshot(**overrides) -> OptionSnapshot:
    payload = {
        "timestamp_utc": datetime(2026, 3, 28, tzinfo=timezone.utc),
        "symbol": "AAPL",
        "option_symbol": "AAPL_20260417P180",
        "expiration_date": date(2026, 4, 17),
        "strike": 180.0,
        "option_type": "put",
        "dte": 20,
        "underlying_price": 200.0,
        "bid": 3.0,
        "ask": 3.2,
        "last": 3.1,
        "mid_price": 3.1,
        "spread": 0.2,
        "spread_ratio": 0.0645,
        "volume": 120,
        "open_interest": 800,
        "implied_volatility": 0.35,
        "delta": -0.2,
        "source_name": "sample",
    }
    payload.update(overrides)
    return OptionSnapshot(**payload)


def test_signal_strength_warning_and_strong() -> None:
    settings = Settings(symbols=["AAPL"])
    metrics = AlertMetrics(
        iv_change_vs_prev_pct=20.0,
        iv_change_vs_day_open_pct=18.0,
        iv_zscore=2.4,
        skew_selected=0.11,
        skew_change_abs=0.05,
        skew_change_pct=50.0,
        skew_zscore=2.3,
        skew_method="put_call",
        earnings_date=None,
    )
    assert classify_signal_strength(make_snapshot(), metrics, settings) == "strong"
    metrics.earnings_date = date(2026, 3, 30)
    assert classify_signal_strength(make_snapshot(), metrics, settings) == "warning"


def test_reason_label_earnings_near() -> None:
    settings = Settings(symbols=["AAPL"])
    metrics = AlertMetrics(
        iv_change_vs_prev_pct=20.0,
        iv_change_vs_day_open_pct=10.0,
        iv_zscore=2.2,
        skew_selected=0.08,
        skew_change_abs=0.04,
        skew_change_pct=25.0,
        skew_zscore=2.1,
        skew_method="put_call",
        earnings_date=date(2026, 3, 29),
    )
    assert determine_reason_label(make_snapshot(), metrics, settings) == "earnings_near"
