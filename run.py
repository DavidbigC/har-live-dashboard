"""Entrypoint: `python -m har_application.run`

Starts uvicorn serving the FastAPI app at http://127.0.0.1:8765/
"""
from __future__ import annotations

import os
import uvicorn


def main():
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    uvicorn.run(
        "har_application.backend.main:app",
        host="127.0.0.1", port=8765,
        reload=False, log_level="info",
    )


if __name__ == "__main__":
    main()
