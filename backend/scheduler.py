"""APScheduler wiring for periodic data + strategy jobs."""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from har_application.backend.collectors import hyperliquid as hl
from har_application.backend.collectors import deribit as dr
from har_application.backend import strategy

log = logging.getLogger("har_app.scheduler")

# Cadences (start values; tunable via env in future)
CANDLE_EVERY_SEC = 120          # every 2 min — both collectors
CANDLE_WINDOW_MIN = 5           # always fetch last 5 min (overlap = idempotent upsert)
STRATEGY_EVERY_SEC = 300        # every 5 min


def _job_hl():
    try:
        r = hl.collect(window_minutes=CANDLE_WINDOW_MIN)
        log.info("hl_candles %s", r)
    except Exception:
        log.exception("hl_candles job failed")


def _job_dr():
    try:
        r = dr.collect(window_minutes=CANDLE_WINDOW_MIN)
        log.info("deribit %s", r)
    except Exception:
        log.exception("deribit job failed")


def _job_strategy():
    try:
        r = strategy.evaluate_now(top_k=3)
        log.info("strategy %s", {k: len(v) for k, v in r.items()})
    except Exception:
        log.exception("strategy job failed")


def build() -> BackgroundScheduler:
    sched = BackgroundScheduler(timezone="UTC", job_defaults={
        "coalesce": True, "max_instances": 1, "misfire_grace_time": 60,
    })
    sched.add_job(_job_hl, "interval", seconds=CANDLE_EVERY_SEC,
                  id="hl_candles", next_run_time=None)
    sched.add_job(_job_dr, "interval", seconds=CANDLE_EVERY_SEC,
                  id="deribit", next_run_time=None)
    sched.add_job(_job_strategy, "interval", seconds=STRATEGY_EVERY_SEC,
                  id="strategy", next_run_time=None)
    return sched


def trigger_all_now():
    """Fire each job once synchronously — used at startup to populate."""
    _job_hl()
    _job_dr()
    _job_strategy()
