from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


def load_dotenv(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass
class SkewLiquiditySettings:
    max_spread_ratio: float = 0.20
    min_open_interest: int = 50
    min_volume: int = 1


@dataclass
class SkewSettings:
    enabled: bool = True
    method_priority: list[str] = field(default_factory=lambda: ["put_call", "put_atm"])
    put_target_delta: float = -0.20
    call_target_delta: float = 0.20
    atm_target_delta: float = 0.50
    delta_tolerance: float = 0.05
    skew_change_threshold_abs: float = 0.03
    skew_zscore_threshold: float = 2.0
    min_liquidity_for_skew: SkewLiquiditySettings = field(default_factory=SkewLiquiditySettings)


@dataclass
class RankingSettings:
    mode: str = "yield_plus_skew"
    alpha_iv_change: float = 0.2
    beta_skew: float = 0.3
    gamma_spread: float = 0.3


@dataclass
class AlertChannelSettings:
    notify_info: bool = False
    notify_warning: bool = True
    notify_strong: bool = True


@dataclass
class Settings:
    symbols: list[str]
    option_type: str = "put"
    target_delta_min: float = -0.25
    target_delta_max: float = -0.15
    target_dte_min: int = 20
    target_dte_max: int = 45
    iv_change_threshold_pct: float = 15.0
    iv_zscore_threshold: float = 2.0
    day_open_change_threshold_pct: float = 25.0
    spread_max_ratio: float = 0.15
    min_open_interest: int = 100
    min_volume: int = 10
    polling_interval_minutes: int = 5
    ranking_run_time_jst: str = "07:00"
    timezone: str = "Asia/Tokyo"
    notification_channels: list[str] = field(default_factory=lambda: ["slack"])
    cooldown_minutes: int = 60
    market_wide_ratio_threshold: float = 0.5
    earnings_near_business_days: int = 3
    database_url: str = "sqlite:///data/iv_alerts.db"
    source_name: str = "sample"
    slack_webhook_url: str | None = None
    google_service_account_json: str | None = None
    google_sheet_id: str | None = None
    api_key: str | None = None
    api_base_url: str | None = None
    skew: SkewSettings = field(default_factory=SkewSettings)
    ranking: RankingSettings = field(default_factory=RankingSettings)
    alerts: AlertChannelSettings = field(default_factory=AlertChannelSettings)

    @property
    def database_path(self) -> Path:
        if self.database_url.startswith("sqlite:///"):
            return Path(self.database_url.removeprefix("sqlite:///"))
        raise ValueError(f"Unsupported database_url: {self.database_url}")


def _merge_env(data: dict[str, Any]) -> dict[str, Any]:
    merged = dict(data)
    env_overrides = {
        "database_url": os.getenv("DATABASE_URL"),
        "slack_webhook_url": os.getenv("SLACK_WEBHOOK_URL"),
        "google_service_account_json": os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON"),
        "google_sheet_id": os.getenv("GOOGLE_SHEET_ID"),
        "api_key": os.getenv("OPTIONS_API_KEY"),
        "api_base_url": os.getenv("OPTIONS_API_BASE_URL"),
        "source_name": os.getenv("OPTIONS_SOURCE_NAME"),
    }
    for key, value in env_overrides.items():
        if value:
            merged[key] = value
    return merged


def load_settings(config_path: str | Path = "config.yaml", dotenv_path: str | Path = ".env") -> Settings:
    load_dotenv(Path(dotenv_path))
    raw = _load_config(Path(config_path))
    merged = _merge_env(raw)
    return _settings_from_dict(merged)


def _settings_from_dict(data: dict[str, Any]) -> Settings:
    payload = dict(data)
    skew_data = payload.pop("skew", {}) or {}
    ranking_data = payload.pop("ranking", {}) or {}
    alerts_data = payload.pop("alerts", {}) or {}

    skew_liquidity = SkewLiquiditySettings(**(skew_data.pop("min_liquidity_for_skew", {}) or {}))
    skew = SkewSettings(min_liquidity_for_skew=skew_liquidity, **skew_data)
    ranking = RankingSettings(**ranking_data)
    alerts = AlertChannelSettings(**alerts_data)
    return Settings(skew=skew, ranking=ranking, alerts=alerts, **payload)


def _load_config(config_path: Path) -> dict[str, Any]:
    text = config_path.read_text(encoding="utf-8")
    if yaml is not None:
        return yaml.safe_load(text) or {}
    return _parse_yaml_like(text)


def _parse_yaml_like(text: str) -> dict[str, Any]:
    lines = [line.rstrip("\n") for line in text.splitlines()]

    def parse_block(start: int, indent: int) -> tuple[Any, int]:
        mapping: dict[str, Any] = {}
        sequence: list[Any] | None = None
        index = start
        while index < len(lines):
            raw = lines[index]
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                index += 1
                continue
            current_indent = len(raw) - len(raw.lstrip(" "))
            if current_indent < indent:
                break
            if stripped.startswith("- "):
                if sequence is None:
                    sequence = []
                value_text = stripped[2:].strip()
                if value_text:
                    sequence.append(_parse_scalar(value_text))
                    index += 1
                    continue
                nested, next_index = parse_block(index + 1, current_indent + 2)
                sequence.append(nested)
                index = next_index
                continue

            if sequence is not None:
                break

            key, value = stripped.split(":", 1)
            key = key.strip()
            value = value.strip()
            if value:
                mapping[key] = _parse_scalar(value)
                index += 1
                continue

            nested, next_index = parse_block(index + 1, current_indent + 2)
            mapping[key] = nested
            index = next_index

        return (sequence if sequence is not None else mapping), index

    parsed, _ = parse_block(0, 0)
    return parsed if isinstance(parsed, dict) else {}


def _parse_scalar(value: str) -> Any:
    value = value.strip().strip('"').strip("'")
    lowered = value.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value
