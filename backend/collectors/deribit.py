"""Deribit 1-minute perp + DVOL collector.

Public endpoints:
  GET /api/v2/public/get_tradingview_chart_data
      params: instrument_name, resolution=1, start_timestamp, end_timestamp
      returns: { result: { ticks:[ms], open:[], high:[], low:[], close:[], volume:[] } }

  GET /api/v2/public/get_volatility_index_data
      params: currency, resolution=60 (seconds), start_timestamp, end_timestamp
      returns: { result: { data: [[ms,o,h,l,c], ...] } }
"""
from __future__ import annotations

import time
from typing import Iterable

import httpx

from har_application.backend import db

BASE = "https://www.deribit.com/api/v2/public"
PERPS = {"ETH": "ETH_USDC-PERPETUAL", "BTC": "BTC_USDC-PERPETUAL"}
TIMEOUT = 15.0


def _fetch_perp_candles(instrument: str, start_ms: int, end_ms: int) -> dict:
    with httpx.Client(timeout=TIMEOUT) as cl:
        r = cl.get(f"{BASE}/get_tradingview_chart_data", params={
            "instrument_name": instrument, "resolution": "1",
            "start_timestamp": start_ms, "end_timestamp": end_ms,
        })
        r.raise_for_status()
        return r.json().get("result", {}) or {}


def _fetch_dvol(currency: str, start_ms: int, end_ms: int) -> list[list]:
    with httpx.Client(timeout=TIMEOUT) as cl:
        r = cl.get(f"{BASE}/get_volatility_index_data", params={
            "currency": currency, "resolution": "60",
            "start_timestamp": start_ms, "end_timestamp": end_ms,
        })
        r.raise_for_status()
        return r.json().get("result", {}).get("data", []) or []


def _candles_to_rows(asset: str, instrument: str, payload: dict) -> list[tuple]:
    ticks = payload.get("ticks") or []
    o = payload.get("open") or []; h = payload.get("high") or []
    l = payload.get("low") or [];   c = payload.get("close") or []
    v = payload.get("volume") or []
    rows = []
    for i, t in enumerate(ticks):
        try:
            rows.append((
                "deribit", asset.upper(), instrument,
                int(t),
                float(o[i]), float(h[i]), float(l[i]), float(c[i]),
                float(v[i]) if i < len(v) else 0.0, 0,
            ))
        except (IndexError, ValueError, TypeError):
            continue
    return rows


def _dvol_to_rows(asset: str, raw: list) -> list[tuple]:
    rows = []
    for entry in raw:
        try:
            ts, o, h, l, c = entry
            rows.append((asset.upper(), int(ts), float(o), float(h), float(l), float(c)))
        except (ValueError, TypeError):
            continue
    return rows


def collect(window_minutes: int = 5) -> dict:
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - window_minutes * 60 * 1000
    n_candles = 0; n_dvol = 0; detail = []
    for asset, inst in PERPS.items():
        try:
            payload = _fetch_perp_candles(inst, start_ms, end_ms)
            n_candles += db.upsert_candles(_candles_to_rows(asset, inst, payload))
            detail.append(f"{asset}_perp={len(payload.get('ticks') or [])}")
        except Exception as e:
            detail.append(f"{asset}_perp!!{type(e).__name__}:{e}")
        try:
            raw = _fetch_dvol(asset, start_ms, end_ms)
            n_dvol += db.upsert_dvol(_dvol_to_rows(asset, raw))
            detail.append(f"{asset}_dvol={len(raw)}")
        except Exception as e:
            detail.append(f"{asset}_dvol!!{type(e).__name__}:{e}")
    status = "ok" if (n_candles + n_dvol) > 0 else "warn"
    db.log_run("deribit_candles_dvol", end_ms, status, n_candles + n_dvol, ";".join(detail))
    return {"status": status, "candles_rows": n_candles, "dvol_rows": n_dvol,
            "detail": ";".join(detail)}


if __name__ == "__main__":
    db.init_db()
    print(collect(window_minutes=10))
