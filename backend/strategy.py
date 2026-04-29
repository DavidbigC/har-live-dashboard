"""Bridge between the application and the validated `volprediction` advisor.

We do NOT re-implement the strategy here. We import `vol_advisor.advise()`
which reads the research DuckDB at the latest hourly tick and returns a
ranked list of suggestions. We log the result into the application DB so
the dashboard can show "current position to hold" and a history.
"""
from __future__ import annotations

import time
from dataclasses import asdict
from typing import Any

from har_application.backend import db


def evaluate_now(top_k: int = 3) -> dict:
    """Call the validated advisor and persist the result.

    Returns a dict { asset -> [pick dict, ...] }.
    """
    # Heavy import is deferred so the API server starts fast.
    from volprediction.vol_advisor import advise

    picks = advise(top_k=top_k, verbose=False)
    by_asset: dict[str, list[dict[str, Any]]] = {"ETH": [], "BTC": []}
    for p in picks:
        d = asdict(p)
        a = d["asset"].upper()
        by_asset.setdefault(a, []).append(d)

    ts_ms = int(time.time() * 1000)
    n = db.log_advice(ts_ms, by_asset)
    db.log_run("strategy_eval", ts_ms,
               "ok" if n > 0 else "warn", n,
               ";".join(f"{a}={len(v)}" for a, v in by_asset.items()))
    return by_asset


if __name__ == "__main__":
    db.init_db()
    res = evaluate_now()
    for a, ps in res.items():
        print(a, len(ps), "picks")
        for p in ps:
            print("  ", p["intent"], p["horizon_d"], "d", "edge",
                  p["expected_edge_pct_spot"])
