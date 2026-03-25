from __future__ import annotations

import logging
import time
from datetime import datetime

from .config import load_settings
from .main_earnings import run_earnings_update
from .main_monitor import run_monitor
from .main_ranking import run_ranking

logger = logging.getLogger(__name__)


def run_monitor_loop(config_path: str = "config.yaml", dotenv_path: str = ".env") -> None:
    settings = load_settings(config_path, dotenv_path)
    interval_seconds = settings.polling_interval_minutes * 60
    while True:
        run_monitor(config_path=config_path, dotenv_path=dotenv_path)
        time.sleep(interval_seconds)


def run_daily_jobs(config_path: str = "config.yaml", dotenv_path: str = ".env") -> None:
    logger.info("Starting daily jobs at %s", datetime.now().isoformat())
    run_earnings_update(config_path=config_path, dotenv_path=dotenv_path)
    run_ranking(config_path=config_path, dotenv_path=dotenv_path)
