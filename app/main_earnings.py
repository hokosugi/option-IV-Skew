from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from .config import load_settings
from .logging_utils import configure_logging
from .models import connect_db, initialize_database
from .repository import upsert_earnings_date

logger = logging.getLogger(__name__)


def fetch_sample_earnings_calendar(symbols: list[str]) -> dict[str, date]:
    today = datetime.now(timezone.utc).date()
    return {symbol: today + timedelta(days=14) for symbol in symbols}


def run_earnings_update(config_path: str = "config.yaml", dotenv_path: str = ".env") -> None:
    settings = load_settings(config_path, dotenv_path)
    configure_logging()
    conn = connect_db(settings.database_path)
    initialize_database(conn)

    for symbol, earnings_date in fetch_sample_earnings_calendar(settings.symbols).items():
        upsert_earnings_date(
            conn,
            symbol=symbol,
            earnings_date=earnings_date,
            source="sample",
            updated_at=datetime.now(timezone.utc),
        )
        logger.info("Updated earnings date for %s -> %s", symbol, earnings_date)


if __name__ == "__main__":
    run_earnings_update()
