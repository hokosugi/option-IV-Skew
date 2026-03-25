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
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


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


def load_settings(
    config_path: str | Path = "config.yaml",
    dotenv_path: str | Path = ".env",
) -> Settings:
    load_dotenv(Path(dotenv_path))
    raw = _load_config(Path(config_path))
    merged = _merge_env(raw)
    return Settings(**merged)


def _load_config(config_path: Path) -> dict[str, Any]:
    text = config_path.read_text(encoding="utf-8")
    if yaml is not None:
        return yaml.safe_load(text) or {}
    return _parse_simple_yaml(text)


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    current_list_key: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line.startswith("  - ") and current_list_key:
            result.setdefault(current_list_key, []).append(_parse_scalar(stripped[2:].strip()))
            continue
        current_list_key = None
        if ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not value:
            result[key] = []
            current_list_key = key
        else:
            result[key] = _parse_scalar(value)
    return result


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
