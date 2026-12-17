"""
Builds the ASGI application.

Why this exists
---------------
The FastAPI app used to be constructed inside the body of `main.py serve`, so
nothing could import it. Every standard ASGI host — uvicorn/gunicorn with a
module path, a container CMD, Fly, ECS, an ASGI adapter — needs
``module:app``, and a Vercel build failed for exactly this reason with
``PYTHON_ENTRYPOINT_NOT_FOUND``.

The factory also adds what a deployed service needs and this one lacked:
liveness and readiness probes, a request id on every log line, and settings
validated at start-up so a bad deploy fails immediately and visibly rather than
serving broken requests.
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from src import logging_config
from src.health import readiness
from src.settings import Settings, SettingsError

log = logging_config.get_logger("hcai.app")

BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

def create_app(settings: Settings | None = None, enable_learning: bool = True,
               strict: bool = True) -> FastAPI:
    """
    Build the application.

    strict=True refuses to start on invalid configuration. A deployment that
    cannot persist anything should fail at boot, where a human sees it, rather
    than accepting writes it will lose.
    """
    settings = settings or Settings.from_env()
    logging_config.configure(settings.log_level, settings.log_format)

    if strict:
        try:
            settings.require("server")
        except SettingsError:
            log.critical("refusing to start: invalid configuration",
                         extra={"problems": "; ".join(settings.problems("server"))})
            raise

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        log.info("starting", extra={
            "generation_mode": settings.generation_mode,
            "persistence_mode": settings.persistence_mode,
            "model": settings.claude_model,
            "learning_enabled": enable_learning,
        })
        if settings.uses_service_key:
            # Operators must not believe RLS is protecting them when it is not.
            log.warning(
                "Supabase service role key in use — Row Level Security is bypassed; "
                "tenant isolation rests entirely on application-layer checks"
            )
        pipeline = None
        if enable_learning:
            try:
                from src.ml.continuous_learning import ContinuousLearningPipeline
                pipeline = ContinuousLearningPipeline()
                pipeline.start()
                log.info("continuous learning pipeline started")
            except ImportError:
                log.warning("APScheduler not installed; continuous learning disabled")
        try:
            yield
        finally:
            if pipeline is not None:
                pipeline.stop()
                log.info("continuous learning pipeline stopped")

    app = FastAPI(
        title="HCAI Compliance Engine",
        description="AHJ feedback collection, continuous learning, and NL query.",
        version="2.0.0",
        lifespan=lifespan,
    )
    app.state.settings = settings

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        """Tag every record from this request, and log one access line."""
        request_id = request.headers.get("x-request-id") or logging_config.new_request_id()
        logging_config.request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={
                "method": request.method, "path": request.url.path})
            raise
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        # Probes would otherwise dominate the log at platform polling rates.
        if request.url.path not in {"/healthz", "/readyz"}:
            log.info("request", extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": elapsed_ms,
            })
        response.headers["x-request-id"] = request_id
        return response

    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        """Liveness: the process is up. Must touch no dependency."""
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    async def readyz():
        """Readiness: safe to send traffic. 503 keeps a broken deploy out of rotation."""
        ready, report = readiness(app.state.settings)
        return JSONResponse(report, status_code=200 if ready else 503)

    from src.api.feedback_endpoints import feedback_router
    from src.api.query_endpoints import query_router
    app.include_router(feedback_router)
    app.include_router(query_router)

    @app.get("/feedback/dashboard/ui", response_class=HTMLResponse, include_in_schema=False)
    async def dashboard_ui():
        html_path = BASE_DIR / "templates" / "feedback_dashboard.html"
        if not html_path.exists():
            return HTMLResponse("<h1>Dashboard template not found</h1>", status_code=404)
        return HTMLResponse(html_path.read_text())

    return app
