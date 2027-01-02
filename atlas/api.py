"""HTTP ingestion, dependency health and observability."""
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import UUID
from fastapi import FastAPI, HTTPException, Request, Query, Path
from fastapi.responses import JSONResponse, PlainTextResponse
from . import __version__
from .config import Settings
from .health import dependency_health
from .pipeline import Pipeline
from .quality import Observation
from .forecast import forecast
from .intelligence import detect
from .orchestration import run_scenario
from .twin import Scenario
from .store import Store, EventConflict
from .telemetry import Metrics, configure_logging, configure_tracing, log_event

def create_app(settings=None, store=None):
    settings = settings or Settings.from_env()
    store = store or Store(settings.database_url)
    metrics = Metrics()
    pipeline = Pipeline(store, metrics, settings.redis_url)
    provider = None

    @asynccontextmanager
    async def lifespan(_app):
        try:
            store.initialize()
            yield
        finally:
            if provider is not None:
                provider.shutdown()

    application = FastAPI(title="ATLAS AI", version=__version__, lifespan=lifespan)
    provider = configure_tracing(settings.otel_endpoint, "atlas-api", application)
    configure_logging()
    application.state.metrics = metrics

    @application.middleware("http")
    async def observe(request: Request, call_next):
        start = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            if request.url.path != "/metrics":
                metrics.request(status, perf_counter() - start)
                log_event("http_request", method=request.method, status=status)

    @application.get("/health/live")
    def live():
        return {"status": "up"}

    @application.get("/health/ready")
    def ready():
        checks = dependency_health(settings, store)
        ok = all(v == "up" for v in checks.values())
        return JSONResponse({"status": "up" if ok else "down", "checks": checks},
                            status_code=200 if ok else 503)

    @application.post("/v1/events", status_code=201)
    def ingest(event: Observation):
        try:
            receipt = pipeline.ingest(event)
        except EventConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        return JSONResponse(receipt, status_code=200 if receipt["duplicate"] else 201)

    @application.get("/v1/events/{event_id}")
    def get_event(event_id: UUID):
        result = pipeline.receipt(str(event_id))
        if result is None:
            raise HTTPException(404, "Event not found")
        return result

    @application.get("/v1/quality/summary")
    def summary():
        return store.summary()

    @application.get("/v1/intelligence/pipelines/{pipeline_name}")
    def pipeline_intelligence(
        pipeline_name: str = Path(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$"),
        limit: int = Query(default=100, ge=9, le=500),
        threshold: float = Query(default=250, gt=0, le=1000000),
        horizon: int = Query(default=3, ge=1, le=24),
    ):
        history = store.latency_history(pipeline_name, limit)
        # Exclude the current observation from the detector baseline.
        try:
            prediction = forecast(history, horizon, threshold)
            detection = detect(history[:-1], history[-1]) if history else {
                "status": "insufficient_history", "score": None}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"pipeline": pipeline_name, "observations": len(history),
                "detection": detection, "forecast": prediction}

    @application.post("/v1/twin/scenarios")
    def twin_scenario(scenario: Scenario):
        return run_scenario(scenario)

    @application.get("/metrics", include_in_schema=False)
    def get_metrics():
        return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4")

    return application

app = create_app()
