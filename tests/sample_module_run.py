from __future__ import annotations

import sys
from datetime import date, datetime, timezone
from pathlib import Path
from pprint import pprint

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.alerts import build_alert_record, compute_metrics, determine_reason_label, should_trigger_alert
from app.config import Settings
from app.filters import filter_candidates
from app.indicators import snapshot_yields, zscore
from app.models import OptionSnapshot


def make_snapshot(
    *,
    option_symbol: str,
    strike: float,
    bid: float,
    ask: float,
    implied_volatility: float,
    delta: float,
    volume: int,
    open_interest: int,
    dte: int = 30,
) -> OptionSnapshot:
    mid_price = (bid + ask) / 2
    spread = ask - bid
    return OptionSnapshot(
        timestamp_utc=datetime(2026, 3, 26, 13, 0, tzinfo=timezone.utc),
        symbol="AAPL",
        option_symbol=option_symbol,
        expiration_date=date(2026, 4, 25),
        strike=strike,
        option_type="put",
        dte=dte,
        underlying_price=205.0,
        bid=bid,
        ask=ask,
        last=mid_price,
        mid_price=mid_price,
        spread=spread,
        spread_ratio=(spread / mid_price) if mid_price else 0.0,
        volume=volume,
        open_interest=open_interest,
        implied_volatility=implied_volatility,
        delta=delta,
        source_name="sample",
    )


def run_sample() -> None:
    settings = Settings(symbols=["AAPL"])

    snapshots = [
        make_snapshot(
            option_symbol="AAPL_20260425P180",
            strike=180.0,
            bid=3.0,
            ask=3.2,
            implied_volatility=0.35,
            delta=-0.20,
            volume=120,
            open_interest=800,
        ),
        make_snapshot(
            option_symbol="AAPL_20260425P160",
            strike=160.0,
            bid=0.3,
            ask=0.7,
            implied_volatility=0.18,
            delta=-0.08,
            volume=2,
            open_interest=20,
        ),
    ]

    candidates = filter_candidates(snapshots, settings)
    print("=== filter_candidates result ===")
    print(f"input={len(snapshots)} candidates={len(candidates)}")
    for snapshot in candidates:
        print(f"kept: {snapshot.option_symbol} delta={snapshot.delta} dte={snapshot.dte}")

    if not candidates:
        print("No candidate found. Sample finished.")
        return

    target = candidates[0]
    iv_history = [0.20, 0.21, 0.22, 0.23, 0.24]
    current_zscore = zscore(target.implied_volatility, iv_history)
    yields = snapshot_yields(target)
    metrics = compute_metrics(
        current_iv=target.implied_volatility,
        previous_iv=0.28,
        day_open_iv=0.27,
        iv_zscore=current_zscore,
        skew_selected=0.08,
        skew_change_abs=0.04,
        skew_change_pct=100.0,
        skew_zscore=2.4,
        skew_method="put_call",
        earnings_date=date(2026, 4, 10),
        market_wide_triggered=False,
    )
    reason_label = determine_reason_label(target, metrics, settings)
    fired = should_trigger_alert(metrics, settings)
    alert_record = build_alert_record(target, metrics, reason_label)

    print("\n=== indicators result ===")
    pprint(
        {
            "iv_history": iv_history,
            "iv_zscore": current_zscore,
            "yields": yields,
        }
    )

    print("\n=== alerts result ===")
    pprint(
        {
            "reason_label": reason_label,
            "should_trigger_alert": fired,
            "alert_record": alert_record,
        }
    )


if __name__ == "__main__":
    run_sample()
