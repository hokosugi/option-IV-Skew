from datetime import date, datetime, timezone

from app.config import Settings
from app.filters import filter_candidates, filter_skew_components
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
        "implied_volatility": 0.30,
        "delta": -0.2,
        "source_name": "sample",
    }
    payload.update(overrides)
    return OptionSnapshot(**payload)


def test_filter_candidates_keeps_valid_contract() -> None:
    settings = Settings(symbols=["AAPL"])
    assert len(filter_candidates([make_snapshot()], settings)) == 1


def test_spread_too_wide_is_excluded_from_skew_components() -> None:
    settings = Settings(symbols=["AAPL"])
    snapshots = [
        make_snapshot(option_symbol="AAPL_20260417P180"),
        make_snapshot(option_symbol="AAPL_20260417C220", option_type="call", delta=0.2, spread_ratio=0.30),
    ]
    eligible = filter_skew_components(snapshots, settings)
    assert len(eligible) == 1
    assert eligible[0].option_symbol == "AAPL_20260417P180"
