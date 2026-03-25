from datetime import date, datetime, timezone

from app.config import Settings
from app.filters import filter_candidates
from app.models import OptionSnapshot


def make_snapshot(**overrides) -> OptionSnapshot:
    payload = {
        "timestamp_utc": datetime(2026, 3, 25, tzinfo=timezone.utc),
        "symbol": "AAPL",
        "option_symbol": "AAPL_20260417P180",
        "expiration_date": date(2026, 4, 17),
        "strike": 180.0,
        "option_type": "put",
        "dte": 23,
        "underlying_price": 200.0,
        "bid": 2.9,
        "ask": 3.1,
        "last": 3.0,
        "mid_price": 3.0,
        "spread": 0.2,
        "spread_ratio": 0.0667,
        "volume": 100,
        "open_interest": 500,
        "implied_volatility": 0.3,
        "delta": -0.2,
        "source_name": "sample",
    }
    payload.update(overrides)
    return OptionSnapshot(**payload)


def test_filter_candidates_keeps_valid_contract() -> None:
    settings = Settings(symbols=["AAPL"])
    candidates = filter_candidates([make_snapshot()], settings)
    assert len(candidates) == 1


def test_filter_candidates_rejects_bad_spread() -> None:
    settings = Settings(symbols=["AAPL"])
    candidates = filter_candidates([make_snapshot(spread_ratio=0.25)], settings)
    assert candidates == []
