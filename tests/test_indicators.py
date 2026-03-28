from datetime import date, datetime, timezone

from app.config import Settings
from app.indicators import (
    compute_ranking_score,
    compute_selected_skew,
    compute_skew_change,
    compute_skew_zscore,
    zscore,
)
from app.models import OptionSnapshot


def make_option(option_symbol: str, option_type: str, delta: float, strike: float, iv: float, **overrides) -> OptionSnapshot:
    bid = overrides.pop("bid", 2.0)
    ask = overrides.pop("ask", 2.2)
    mid = (bid + ask) / 2
    payload = {
        "timestamp_utc": datetime(2026, 3, 28, tzinfo=timezone.utc),
        "symbol": "TSLA",
        "option_symbol": option_symbol,
        "expiration_date": date(2026, 5, 15),
        "strike": strike,
        "option_type": option_type,
        "dte": 28,
        "underlying_price": 250.0,
        "bid": bid,
        "ask": ask,
        "last": mid,
        "mid_price": mid,
        "spread": ask - bid,
        "spread_ratio": (ask - bid) / mid,
        "volume": 50,
        "open_interest": 200,
        "implied_volatility": iv,
        "delta": delta,
        "source_name": "sample",
    }
    payload.update(overrides)
    return OptionSnapshot(**payload)


def test_put_call_skew_calculation() -> None:
    settings = Settings(symbols=["TSLA"])
    group = [
        make_option("TSLA_P225", "put", -0.21, 225, 0.62),
        make_option("TSLA_C280", "call", 0.19, 280, 0.47),
        make_option("TSLA_C250", "call", 0.50, 250, 0.50),
    ]
    skew, method, _, _ = compute_selected_skew(group, settings)
    assert method == "put_call"
    assert round(skew or 0, 4) == 0.15


def test_put_atm_fallback() -> None:
    settings = Settings(symbols=["TSLA"])
    group = [
        make_option("TSLA_P225", "put", -0.20, 225, 0.60),
        make_option("TSLA_C250", "call", 0.50, 250, 0.48),
    ]
    skew, method, _, _ = compute_selected_skew(group, settings)
    assert method == "put_atm"
    assert round(skew or 0, 4) == 0.12


def test_skew_returns_none_when_unavailable() -> None:
    settings = Settings(symbols=["TSLA"])
    group = [make_option("TSLA_P225", "put", -0.32, 225, 0.60)]
    skew, method, _, _ = compute_selected_skew(group, settings)
    assert skew is None
    assert method is None


def test_skew_change_calculation() -> None:
    change_abs, change_pct = compute_skew_change(0.12, 0.08)
    assert round(change_abs or 0, 4) == 0.04
    assert round(change_pct or 0, 1) == 50.0


def test_skew_zscore_calculation() -> None:
    result = compute_skew_zscore(0.11, [0.02, 0.03, 0.04, 0.05, 0.06])
    assert result is not None
    assert result > 2.0


def test_ranking_mode_yield_plus_skew() -> None:
    settings = Settings(symbols=["TSLA"])
    snapshot = make_option("TSLA_P225", "put", -0.2, 225, 0.60, spread_ratio=0.05, skew_selected=0.12)
    score, skew_component = compute_ranking_score(snapshot, 0.30, 18.0, settings)
    assert score > 0.30
    assert skew_component > 0


def test_zscore_still_available() -> None:
    assert zscore(0.40, [0.20, 0.22, 0.23, 0.25]) is not None
