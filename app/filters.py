from __future__ import annotations

from .config import Settings
from .models import OptionSnapshot


def is_candidate(snapshot: OptionSnapshot, settings: Settings) -> bool:
    if snapshot.option_type != settings.option_type:
        return False
    if snapshot.delta is None:
        return False
    if not (settings.target_delta_min <= snapshot.delta <= settings.target_delta_max):
        return False
    if not (settings.target_dte_min <= snapshot.dte <= settings.target_dte_max):
        return False
    if snapshot.bid <= 0 or snapshot.ask <= 0 or snapshot.mid_price <= 0:
        return False
    if snapshot.implied_volatility is None:
        return False
    if snapshot.spread_ratio > settings.spread_max_ratio:
        return False
    if (snapshot.open_interest or 0) < settings.min_open_interest:
        return False
    if (snapshot.volume or 0) < settings.min_volume:
        return False
    return True


def filter_candidates(snapshots: list[OptionSnapshot], settings: Settings) -> list[OptionSnapshot]:
    return [snapshot for snapshot in snapshots if is_candidate(snapshot, settings)]


def is_skew_component_eligible(snapshot: OptionSnapshot, settings: Settings) -> bool:
    if snapshot.delta is None or snapshot.implied_volatility is None:
        return False
    if snapshot.bid <= 0 or snapshot.ask <= 0 or snapshot.mid_price <= 0:
        return False
    liquidity = settings.skew.min_liquidity_for_skew
    if snapshot.spread_ratio > liquidity.max_spread_ratio:
        return False
    if (snapshot.open_interest or 0) < liquidity.min_open_interest:
        return False
    if (snapshot.volume or 0) < liquidity.min_volume:
        return False
    return True


def filter_skew_components(snapshots: list[OptionSnapshot], settings: Settings) -> list[OptionSnapshot]:
    return [snapshot for snapshot in snapshots if is_skew_component_eligible(snapshot, settings)]
