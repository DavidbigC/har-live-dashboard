"""FastAPI application — REST endpoints + static frontend."""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from har_application.backend import db, scheduler

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("har_app.api")

FRONT_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    log.info("DB initialised at %s", db.DB_PATH)
    sched = scheduler.build()
    sched.start()
    log.info("scheduler started")
    # Kick all jobs once at boot so the dashboard has data immediately.
    try:
        scheduler.trigger_all_now()
    except Exception:
        log.exception("startup trigger failed (continuing)")
    app.state.sched = sched
    yield
    sched.shutdown(wait=False)


app = FastAPI(title="HAR Application", lifespan=lifespan)


# ── API ──────────────────────────────────────────────────────────────────────
@app.get("/api/health")
def health():
    return {"ok": True, "ts_ms": int(time.time() * 1000),
            "stats": db.db_stats()}


@app.get("/api/candles")
def candles(asset: str = Query(...), source: str = "hyperliquid",
            minutes: int = 240):
    rows = db.get_candles(asset, source, minutes)
    return {"asset": asset.upper(), "source": source, "n": len(rows),
            "rows": rows}


@app.get("/api/dvol")
def dvol(asset: str = Query(...), minutes: int = 240):
    rows = db.get_dvol(asset, minutes)
    return {"asset": asset.upper(), "n": len(rows), "rows": rows}


@app.get("/api/strategy/latest")
def strategy_latest():
    rows = db.get_latest_advice()
    return {"n": len(rows), "rows": rows}


@app.post("/api/strategy/refresh")
def strategy_refresh():
    from har_application.backend import strategy as st
    res = st.evaluate_now(top_k=3)
    return {"ok": True, "by_asset": {k: len(v) for k, v in res.items()}}


@app.get("/api/runs")
def runs(limit: int = 30):
    return {"rows": db.get_recent_runs(limit)}


# ── Frontend (static) ────────────────────────────────────────────────────────
@app.get("/")
def index():
    p = FRONT_DIR / "index.html"
    if not p.exists():
        return JSONResponse({"error": "frontend missing"}, status_code=500)
    return FileResponse(p)


# Mount static AFTER routes so /api/* takes precedence
app.mount("/static", StaticFiles(directory=str(FRONT_DIR)), name="static")
