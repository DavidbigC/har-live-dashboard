# HAR Application

A self-contained web app that:

1. Continuously collects 1-minute candles from **Hyperliquid perps** (ETH, BTC)
   and **Deribit** (perp index + DVOL) into a local SQLite database.
2. Runs the validated **Model B v4 vol advisor** on the latest data tick and
   exposes the current recommendation through a REST API.
3. Serves a single-page **dashboard** that auto-refreshes every minute and
   shows: live candles, the current trade ticket per asset, vol curve,
   regime label, and the running track record.

This subfolder is **independent** from the research code in
`../volprediction/` — it only imports the validated advisor module via
the parent package path. The two databases are also separate:

| Path                                               | Owner        | Purpose                       |
|---------------------------------------------------|--------------|-------------------------------|
| `../hyperliquid_win.duckdb`                        | research      | hourly DVOL/regime panel     |
| `har_application/data/har_app.sqlite`              | application   | live 1m candles + advice log |

## Layout

```
har_application/
├─ backend/
│  ├─ main.py             FastAPI app + scheduler wiring
│  ├─ db.py               SQLite schema + DAO
│  ├─ collectors/
│  │  ├─ hyperliquid.py   1m candle fetcher (ETH, BTC perps)
│  │  └─ deribit.py       1m perp-index + DVOL fetcher
│  ├─ scheduler.py        APScheduler periodic jobs
│  └─ strategy.py         bridge to volprediction.vol_advisor
├─ frontend/
│  ├─ index.html          dashboard shell
│  └─ app.js              fetch + Plotly render
├─ data/                  (created at first run; sqlite file lives here)
└─ run.py                 entrypoint: uvicorn + scheduler boot
```

## Run

```
$env:PYTHONIOENCODING="utf-8"
python -m har_application.run
```

Then open http://127.0.0.1:8765/

## Schedule (defaults)

- Hyperliquid perp candles: **every 2 minutes**, fetches the last 5 min window.
- Deribit perp + DVOL: **every 2 minutes**, fetches the last 5 min window.
- Strategy re-evaluation: **every 5 minutes**, snapshot logged to DB.

All cadences are tunable in `backend/scheduler.py`.
