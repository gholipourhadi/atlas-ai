"""Process-local Prometheus metrics, structured logs and optional OTLP tracing."""
from collections import Counter
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from threading import Lock, Thread

logger = logging.getLogger("atlas")

def configure_logging():
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

def log_event(name: str, **fields):
    # Caller supplies only explicit operational metadata, never raw payloads.
    logger.info(json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(),
                            "event": name, **fields}, sort_keys=True))

class Metrics:
    def __init__(self):
        self.lock = Lock()
        self.events = Counter(dict.fromkeys(("accepted", "rejected", "duplicate", "conflict", "quarantined"), 0))
        self.requests = Counter(dict.fromkeys(("2xx", "3xx", "4xx", "5xx"), 0))
        self.duration = 0.0

    def event(self, outcome):
        with self.lock:
            if outcome not in self.events:
                raise ValueError("Unknown event outcome")
            self.events[outcome] += 1

    def request(self, status, elapsed):
        key = f"{status // 100}xx"
        if key in self.requests:
            with self.lock:
                self.requests[key] += 1
                self.duration += max(0.0, elapsed)

    def render(self):
        with self.lock:
            lines = ["# HELP atlas_events_total Ingestion outcomes in this process.",
                     "# TYPE atlas_events_total counter"]
            lines += [f'atlas_events_total{{outcome="{k}"}} {v}' for k, v in self.events.items()]
            lines += ["# HELP atlas_http_requests_total HTTP requests by status class.",
                      "# TYPE atlas_http_requests_total counter"]
            lines += [f'atlas_http_requests_total{{status_class="{k}"}} {v}' for k, v in self.requests.items()]
            lines += ["# HELP atlas_http_duration_seconds Total HTTP duration and count.",
                      "# TYPE atlas_http_duration_seconds summary",
                      f"atlas_http_duration_seconds_count {sum(self.requests.values())}",
                      f"atlas_http_duration_seconds_sum {self.duration:.9f}"]
            return "\n".join(lines) + "\n"

def serve_metrics(metrics, port=9100):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/metrics":
                self.send_error(404)
                return
            data = metrics.render().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    return server

def configure_tracing(endpoint, service, app=None):
    if not endpoint:
        return None
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    if app is not None:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
    return provider
