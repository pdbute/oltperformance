"""Aplicación FastAPI para OLT Perf Tester API."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from olt_perf_tester.web.routes import router
from olt_perf_tester.web.sse import sse_router

app = FastAPI(title="OLT Perf Tester API")

# Include API routers
app.include_router(router)
app.include_router(sse_router)

# Mount static files for the frontend SPA
_static_dir = Path(__file__).parent / "static"
if _static_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(_static_dir), html=True), name="static")
