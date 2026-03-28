from __future__ import annotations

from math import sqrt
from statistics import mean

from .config import Settings
from .filters import filter_skew_components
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
    return ((current - reference) / abs(reference)) * 100


def rolling_mean(values: list[float]) -> float | None:
    return mean(values) if values else None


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


def select_nearest_delta_option(options: list[OptionSnapshot], target_delta: float, option_type: str) -> OptionSnapshot | None:
    matching = [option for option in options if option.option_type == option_type and option.delta is not None]
    if not matching:
        return None
    return min(matching, key=lambda option: abs((option.delta or 0.0) - target_delta))


def compute_skew_rr(option_chain_group: list[OptionSnapshot], settings: Settings) -> float | None:
    eligible = filter_skew_components(option_chain_group, settings)
    put_option = select_nearest_delta_option(eligible, settings.skew.put_target_delta, "put")
    call_option = select_nearest_delta_option(eligible, settings.skew.call_target_delta, "call")
    if not put_option or not call_option:
        return None
    if abs((put_option.delta or 0.0) - settings.skew.put_target_delta) > settings.skew.delta_tolerance:
        return None
    if abs((call_option.delta or 0.0) - settings.skew.call_target_delta) > settings.skew.delta_tolerance:
        return None
    return put_option.implied_volatility - call_option.implied_volatility


def compute_skew_atm(option_chain_group: list[OptionSnapshot], settings: Settings) -> float | None:
    eligible = filter_skew_components(option_chain_group, settings)
    put_option = select_nearest_delta_option(eligible, settings.skew.put_target_delta, "put")
    if not put_option or abs((put_option.delta or 0.0) - settings.skew.put_target_delta) > settings.skew.delta_tolerance:
        return None

    atm_call = select_nearest_delta_option(eligible, settings.skew.atm_target_delta, "call")
    if atm_call and abs((atm_call.delta or 0.0) - settings.skew.atm_target_delta) <= settings.skew.delta_tolerance:
        return put_option.implied_volatility - atm_call.implied_volatility

    calls = [option for option in eligible if option.option_type == "call"]
    if not calls:
        return None
    underlying_price = put_option.underlying_price
    strike_nearest = min(calls, key=lambda option: abs(option.strike - underlying_price))
    return put_option.implied_volatility - strike_nearest.implied_volatility


def compute_selected_skew(option_chain_group: list[OptionSnapshot], settings: Settings) -> tuple[float | None, str | None, float | None, float | None]:
    skew_rr = compute_skew_rr(option_chain_group, settings) if settings.skew.enabled else None
    skew_atm = compute_skew_atm(option_chain_group, settings) if settings.skew.enabled else None

    for method in settings.skew.method_priority:
        if method == "put_call" and skew_rr is not None:
            return skew_rr, "put_call", skew_rr, skew_atm
        if method == "put_atm" and skew_atm is not None:
            return skew_atm, "put_atm", skew_rr, skew_atm
    return None, None, skew_rr, skew_atm


def compute_skew_change(current_skew: float | None, prev_skew: float | None) -> tuple[float | None, float | None]:
    if current_skew is None or prev_skew is None:
        return None, None
    change_abs = current_skew - prev_skew
    change_pct = (change_abs / abs(prev_skew) * 100) if prev_skew != 0 else None
    return change_abs, change_pct


def compute_skew_zscore(current_skew: float | None, history: list[float]) -> float | None:
    if current_skew is None:
        return None
    return zscore(current_skew, history)


def compute_ranking_score(
    snapshot: OptionSnapshot,
    annualized_yield_strike_value: float,
    iv_change_pct: float | None,
    settings: Settings,
) -> tuple[float, float]:
    mode = settings.ranking.mode
    normalized_iv_change = max(iv_change_pct or 0.0, 0.0) / max(settings.iv_change_threshold_pct, 1.0)
    normalized_skew = max(snapshot.skew_selected or 0.0, 0.0) / max(settings.skew.skew_change_threshold_abs, 0.01)
    spread_penalty = settings.ranking.gamma_spread * snapshot.spread_ratio
    skew_component = settings.ranking.beta_skew * normalized_skew

    if mode == "yield_only":
        return annualized_yield_strike_value, 0.0
    if mode == "yield_plus_skew":
        score = annualized_yield_strike_value + skew_component - spread_penalty
        return score, skew_component

    score = (
        annualized_yield_strike_value
        + settings.ranking.alpha_iv_change * normalized_iv_change
        + skew_component
        - spread_penalty
    )
    return score, skew_component
