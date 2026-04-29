"""SQLite schema and data-access helpers for the HAR application."""
from __future__ import annotations

import sqlite3
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "har_app.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS candles_1m (
    source        TEXT NOT NULL,        -- 'hyperliquid' | 'deribit'
    asset         TEXT NOT NULL,        -- 'ETH' | 'BTC'
    instrument    TEXT NOT NULL,        -- e.g. 'ETH' (HL coin) or 'ETH_USDC-PERPETUAL'
    ts_ms         INTEGER NOT NULL,     -- bar OPEN epoch ms (UTC)
    open          REAL,
    high          REAL,
    low           REAL,
    close         REAL,
    volume        REAL,
    n_trades      INTEGER,
    PRIMARY KEY (source, instrument, ts_ms)
);
CREATE INDEX IF NOT EXISTS ix_candles_asset_ts ON candles_1m (asset, ts_ms);

CREATE TABLE IF NOT EXISTS dvol_1m (
    asset      TEXT NOT NULL,            -- 'ETH' | 'BTC'
    ts_ms      INTEGER NOT NULL,
    open       REAL, high REAL, low REAL, close REAL,
    PRIMARY KEY (asset, ts_ms)
);

CREATE TABLE IF NOT EXISTS advice_log (
    ts_ms          INTEGER NOT NULL,     -- when the advisor was called
    asset          TEXT NOT NULL,
    rank           INTEGER NOT NULL,     -- 1=top pick
    side           TEXT, structure TEXT,
    horizon_h      INTEGER, horizon_d REAL,
    intent         TEXT,
    spot           REAL,
    strike_atm     REAL, strike_up REAL, strike_dn REAL,
    iv_atm_pct     REAL, iv_call_pct REAL, iv_put_pct REAL,
    forecast_rv_pct REAL, vrp_vol_pts REAL,
    expected_edge_pct_spot REAL,
    expected_win_rate REAL,
    historical_n   INTEGER,
    sharpe_per_trade REAL,
    regime         TEXT,
    rationale      TEXT,
    PRIMARY KEY (ts_ms, asset, rank)
);

CREATE TABLE IF NOT EXISTS collector_runs (
    job        TEXT NOT NULL,
    ts_ms      INTEGER NOT NULL,
    status     TEXT,         -- 'ok' | 'error'
    rows       INTEGER,
    detail     TEXT,
    PRIMARY KEY (job, ts_ms)
);
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH, isolation_level=None, timeout=30)
    c.execute("PRAGMA journal_mode=WAL;")
    c.execute("PRAGMA synchronous=NORMAL;")
    try:
        yield c
    finally:
        c.close()


def init_db() -> None:
    with conn() as c:
        c.executescript(SCHEMA)


# ── writers ──────────────────────────────────────────────────────────────────
def upsert_candles(rows: Iterable[tuple]) -> int:
    rows = list(rows)
    if not rows:
        return 0
    with conn() as c:
        c.executemany(
            """INSERT OR REPLACE INTO candles_1m
               (source, asset, instrument, ts_ms, open, high, low, close, volume, n_trades)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            rows,
        )
    return len(rows)


def upsert_dvol(rows: Iterable[tuple]) -> int:
    rows = list(rows)
    if not rows:
        return 0
    with conn() as c:
        c.executemany(
            """INSERT OR REPLACE INTO dvol_1m
               (asset, ts_ms, open, high, low, close) VALUES (?,?,?,?,?,?)""",
            rows,
        )
    return len(rows)


def log_advice(ts_ms: int, picks_by_asset: dict) -> int:
    rows = []
    for asset, picks in picks_by_asset.items():
        for i, p in enumerate(picks, 1):
            rows.append((
                ts_ms, asset.upper(), i,
                p.get("side"), p.get("structure"),
                p.get("horizon_h"), p.get("horizon_d"),
                p.get("intent"),
                p.get("spot"),
                p.get("strike_atm"), p.get("strike_up"), p.get("strike_dn"),
                p.get("iv_atm_pct"), p.get("iv_call_pct"), p.get("iv_put_pct"),
                p.get("forecast_rv_pct"), p.get("vrp_vol_pts"),
                p.get("expected_edge_pct_spot"),
                p.get("expected_win_rate"),
                p.get("historical_n"),
                p.get("sharpe_per_trade"),
                p.get("regime"),
                p.get("rationale"),
            ))
    if not rows:
        return 0
    with conn() as c:
        c.executemany("""INSERT OR REPLACE INTO advice_log VALUES
            (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
    return len(rows)


def log_run(job: str, ts_ms: int, status: str, rows: int, detail: str = "") -> None:
    with conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO collector_runs VALUES (?,?,?,?,?)",
            (job, ts_ms, status, rows, detail[:500]),
        )


# ── readers ──────────────────────────────────────────────────────────────────
def get_candles(asset: str, source: str, minutes: int = 240) -> list[dict]:
    """Most-recent N minutes of 1m bars."""
    import time
    since = int(time.time() * 1000) - minutes * 60 * 1000
    with conn() as c:
        cur = c.execute(
            """SELECT ts_ms, open, high, low, close, volume
               FROM candles_1m
               WHERE asset=? AND source=? AND ts_ms>=?
               ORDER BY ts_ms""", (asset.upper(), source, since))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def get_dvol(asset: str, minutes: int = 240) -> list[dict]:
    import time
    since = int(time.time() * 1000) - minutes * 60 * 1000
    with conn() as c:
        cur = c.execute(
            """SELECT ts_ms, open, high, low, close FROM dvol_1m
               WHERE asset=? AND ts_ms>=? ORDER BY ts_ms""",
            (asset.upper(), since))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def get_latest_advice() -> list[dict]:
    with conn() as c:
        cur = c.execute(
            """SELECT * FROM advice_log
               WHERE ts_ms = (SELECT MAX(ts_ms) FROM advice_log)
               ORDER BY asset, rank""")
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def get_recent_runs(limit: int = 30) -> list[dict]:
    with conn() as c:
        cur = c.execute(
            """SELECT job, ts_ms, status, rows, detail FROM collector_runs
               ORDER BY ts_ms DESC LIMIT ?""", (limit,))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def db_stats() -> dict:
    with conn() as c:
        out = {}
        for tbl in ("candles_1m", "dvol_1m", "advice_log", "collector_runs"):
            n = c.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            out[tbl] = n
        out["latest_candle_ts"] = c.execute(
            "SELECT MAX(ts_ms) FROM candles_1m").fetchone()[0]
        out["latest_dvol_ts"] = c.execute(
            "SELECT MAX(ts_ms) FROM dvol_1m").fetchone()[0]
        out["latest_advice_ts"] = c.execute(
            "SELECT MAX(ts_ms) FROM advice_log").fetchone()[0]
        out["db_path"] = str(DB_PATH)
        out["db_size_mb"] = round(DB_PATH.stat().st_size / 1e6, 3) if DB_PATH.exists() else 0
        return out
