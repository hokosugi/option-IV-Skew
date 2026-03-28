from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Any

from .models import OptionSnapshot

logger = logging.getLogger(__name__)


@dataclass
class RawOptionContract:
    payload: dict[str, Any]


class OptionsApiClient:
    """
    Sample API client.

    Replace `_request_chain` with your broker/data vendor implementation once the
    provider is selected. All provider-specific mapping should stay inside this file.
    """

    def __init__(
        self,
        base_url: str | None,
        api_key: str | None,
        source_name: str = "sample",
        timeout_seconds: int = 15,
        max_retries: int = 3,
    ) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.source_name = source_name
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def fetch_option_chain(self, symbol: str) -> list[OptionSnapshot]:
        raw_contracts = self._request_chain(symbol)
        return [self._normalize_contract(symbol, contract.payload) for contract in raw_contracts]

    def _request_chain(self, symbol: str) -> list[RawOptionContract]:
        if not self.base_url:
            logger.warning("API base URL is not configured; returning sample chain for %s", symbol)
            return self._sample_chain(symbol)

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        url = f"{self.base_url.rstrip('/')}/options/{symbol}/chain"
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                request = Request(url, headers=headers)
                with urlopen(request, timeout=self.timeout_seconds) as response:
                    status_code = getattr(response, "status", 200)
                    if status_code == 429:
                        sleep_seconds = min(2 ** attempt, 30)
                        logger.warning("Rate limited for %s, backing off %ss", symbol, sleep_seconds)
                        time.sleep(sleep_seconds)
                        continue
                    payload = response.read().decode("utf-8")
                data = __import__("json").loads(payload)
                contracts = data.get("contracts", [])
                return [RawOptionContract(item) for item in contracts]
            except HTTPError as exc:
                last_error = exc
                if exc.code == 429:
                    sleep_seconds = min(2 ** attempt, 30)
                    logger.warning("Rate limited for %s, backing off %ss", symbol, sleep_seconds)
                    time.sleep(sleep_seconds)
                    continue
                logger.warning("API request failed for %s on attempt %s/%s: %s", symbol, attempt, self.max_retries, exc)
                time.sleep(min(2 ** attempt, 10))
            except (URLError, ValueError) as exc:
                last_error = exc
                logger.warning("API request failed for %s on attempt %s/%s: %s", symbol, attempt, self.max_retries, exc)
                time.sleep(min(2 ** attempt, 10))
        if last_error:
            raise RuntimeError(f"Failed to fetch option chain for {symbol}") from last_error
        return []

    def _normalize_contract(self, symbol: str, payload: dict[str, Any]) -> OptionSnapshot:
        bid = float(payload.get("bid", 0) or 0)
        ask = float(payload.get("ask", 0) or 0)
        mid_price = float(payload.get("mark") or payload.get("mid") or ((bid + ask) / 2 if bid and ask else 0))
        spread = max(ask - bid, 0.0)
        spread_ratio = (spread / mid_price) if mid_price > 0 else 999.0
        expiration_date = date.fromisoformat(payload["expiration_date"])
        quote_timestamp = self._parse_timestamp(payload.get("quote_timestamp"))
        dte = max((expiration_date - quote_timestamp.date()).days, 0)

        return OptionSnapshot(
            timestamp_utc=quote_timestamp,
            symbol=symbol,
            option_symbol=payload["option_symbol"],
            expiration_date=expiration_date,
            strike=float(payload["strike"]),
            option_type=str(payload.get("option_type", "put")).lower(),
            dte=dte,
            underlying_price=float(payload["underlying_price"]),
            bid=bid,
            ask=ask,
            last=self._to_optional_float(payload.get("last")),
            mid_price=mid_price,
            spread=spread,
            spread_ratio=spread_ratio,
            volume=self._to_optional_int(payload.get("volume")),
            open_interest=self._to_optional_int(payload.get("open_interest")),
            implied_volatility=float(payload["implied_volatility"]),
            delta=self._to_optional_float(payload.get("delta")),
            gamma=self._to_optional_float(payload.get("gamma")),
            theta=self._to_optional_float(payload.get("theta")),
            vega=self._to_optional_float(payload.get("vega")),
            source_name=self.source_name,
        )

    @staticmethod
    def _parse_timestamp(value: str | None) -> datetime:
        if not value:
            return datetime.now(timezone.utc)
        if value.endswith("Z"):
            value = value.replace("Z", "+00:00")
        return datetime.fromisoformat(value).astimezone(timezone.utc)

    @staticmethod
    def _to_optional_float(value: Any) -> float | None:
        if value is None:
            return None
        return float(value)

    @staticmethod
    def _to_optional_int(value: Any) -> int | None:
        if value is None:
            return None
        return int(value)

    @staticmethod
    def _sample_chain(symbol: str) -> list[RawOptionContract]:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        sample_expiry = date(2026, 4, 17).isoformat()
        return [
            RawOptionContract(
                {
                    "option_symbol": f"{symbol}_20260417P180",
                    "expiration_date": sample_expiry,
                    "strike": 180,
                    "option_type": "put",
                    "bid": 2.95,
                    "ask": 3.15,
                    "last": 3.0,
                    "mark": 3.05,
                    "volume": 125,
                    "open_interest": 640,
                    "implied_volatility": 0.29,
                    "delta": -0.22,
                    "gamma": 0.03,
                    "theta": -0.08,
                    "vega": 0.12,
                    "underlying_price": 201.4,
                    "quote_timestamp": now.isoformat(),
                }
            ),
            RawOptionContract(
                {
                    "option_symbol": f"{symbol}_20260417C220",
                    "expiration_date": sample_expiry,
                    "strike": 220,
                    "option_type": "call",
                    "bid": 2.35,
                    "ask": 2.55,
                    "last": 2.45,
                    "mark": 2.45,
                    "volume": 130,
                    "open_interest": 700,
                    "implied_volatility": 0.22,
                    "delta": 0.21,
                    "gamma": 0.03,
                    "theta": -0.07,
                    "vega": 0.10,
                    "underlying_price": 201.4,
                    "quote_timestamp": now.isoformat(),
                }
            ),
            RawOptionContract(
                {
                    "option_symbol": f"{symbol}_20260417C200",
                    "expiration_date": sample_expiry,
                    "strike": 200,
                    "option_type": "call",
                    "bid": 7.75,
                    "ask": 8.05,
                    "last": 7.9,
                    "mark": 7.9,
                    "volume": 400,
                    "open_interest": 1200,
                    "implied_volatility": 0.24,
                    "delta": 0.49,
                    "gamma": 0.05,
                    "theta": -0.11,
                    "vega": 0.18,
                    "underlying_price": 201.4,
                    "quote_timestamp": now.isoformat(),
                }
            )
        ]
