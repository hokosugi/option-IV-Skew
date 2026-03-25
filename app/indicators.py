from __future__ import annotations

from math import sqrt
from statistics import mean

from .models import OptionSnapshot


def premium_yield_strike(mid_price: float, strike: float) -> float:
    return (mid_price / strike) if strike else 0.0


def premium_yield_underlying(mid_price: float, underlying_price: float) -> float:
    return (mid_price / underlying_price) if underlying_price else 0.0


def annualized_yield(value: float, dte: int) -> float:
    return value * 365 / dte if dte > 0 else 0.0


def pct_change(current: float, reference: float | None) -> float | None:
    if reference in (None, 0):
        return None
    return ((current - reference) / reference) * 100


def rolling_mean(values: list[float]) -> float | None:
    if not values:
        return None
    return mean(values)


def rolling_std(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    avg = mean(values)
    variance = sum((value - avg) ** 2 for value in values) / (len(values) - 1)
    return sqrt(variance)


def zscore(current: float, history: list[float]) -> float | None:
    std = rolling_std(history)
    avg = rolling_mean(history)
    if std in (None, 0) or avg is None:
        return None
    return (current - avg) / std


def snapshot_yields(snapshot: OptionSnapshot) -> dict[str, float]:
    strike_yield = premium_yield_strike(snapshot.mid_price, snapshot.strike)
    underlying_yield = premium_yield_underlying(snapshot.mid_price, snapshot.underlying_price)
    return {
        "premium_yield_strike": strike_yield,
        "premium_yield_underlying": underlying_yield,
        "annualized_yield_strike": annualized_yield(strike_yield, snapshot.dte),
        "annualized_yield_underlying": annualized_yield(underlying_yield, snapshot.dte),
    }
