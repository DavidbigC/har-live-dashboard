"""Hyperliquid 1-minute perp candle collector.

Public endpoint: POST https://api.hyperliquid.xyz/info
  body = {"type":"candleSnapshot","req":{"coin":"ETH","interval":"1m",
                                          "startTime":<ms>,"endTime":<ms>}}
Returns list of {t,T,s,i,o,c,h,l,v,n}.
"""
from __future__ import annotations

import time
from typing import Iterable

import httpx

from har_application.backend import db

API = "https://api.hyperliquid.xyz/info"
ASSETS = ("ETH", "BTC")          # HL coin tickers for perp
TIMEOUT = 15.0


def _fetch_one(coin: str, start_ms: int, end_ms: int) -> list[dict]:
    body = {"type": "candleSnapshot",
            "req": {"coin": coin, "interval": "1m",
                     "startTime": start_ms, "endTime": end_ms}}
    with httpx.Client(timeout=TIMEOUT) as cl:
        r = cl.post(API, json=body)
        r.raise_for_status()
        data = r.json()
    return data if isinstance(data, list) else []


def _to_rows(coin: str, raw: Iterable[dict]) -> list[tuple]:
    out = []
    for c in raw:
        try:
            out.append((
                "hyperliquid", coin.upper(), coin.upper(),
                int(c["t"]),
                float(c["o"]), float(c["h"]), float(c["l"]), float(c["c"]),
                float(c["v"]), int(c.get("n", 0)),
            ))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def collect(window_minutes: int = 5) -> dict:
    """Fetch the last `window_minutes` of 1m bars for each asset, upsert to DB."""
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - window_minutes * 60 * 1000
    n_total = 0
    detail = []
    for coin in ASSETS:
        try:
            raw = _fetch_one(coin, start_ms, end_ms)
            rows = _to_rows(coin, raw)
            n = db.upsert_candles(rows)
            n_total += n
            detail.append(f"{coin}={n}")
        except Exception as e:
            detail.append(f"{coin}!!{type(e).__name__}:{e}")
    status = "ok" if n_total > 0 else "warn"
    db.log_run("hl_candles", end_ms, status, n_total, ";".join(detail))
    return {"status": status, "rows": n_total, "detail": ";".join(detail)}


if __name__ == "__main__":
    db.init_db()
    print(collect(window_minutes=10))
