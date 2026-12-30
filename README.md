# ATLAS AI — Autonomous Self-Healing Data Infrastructure

> Detect. Diagnose. Heal. Evolve.

ATLAS is a local-first infrastructure observability and recovery project. The current development milestone provides durable pipeline-event ingestion, quality checks, health probes, and telemetry. Autonomous diagnosis and recovery are future milestones, not yet available.

## Quick start (local, no infrastructure services)

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
uvicorn atlas.api:app --host 127.0.0.1 --port 8000
```

Open [API docs](http://127.0.0.1:8000/docs). Submit an observation with a current UTC timestamp:

```bash
curl -X POST http://127.0.0.1:8000/v1/events \
  -H 'Content-Type: application/json' \
  -d "{\"event_id\":\"e3341666-55fa-4a25-bb13-1a0137b4a1b7\",\"pipeline\":\"orders\",\"occurred_at\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"records\":100,\"invalid_records\":2,\"latency_ms\":45}"
curl http://127.0.0.1:8000/v1/quality/summary
curl http://127.0.0.1:8000/metrics
```

Use a new UUID for a new observation. Identical event IDs and content are idempotent; inconsistent reuse returns HTTP 409. Quality-rejected events are retained for analysis; malformed HTTP input returns 422.

## Full development stack

Requires Docker Compose v2. Copy `.env.example` to `.env` and choose a unique URL-safe password for the local PostgreSQL database. The example is not a production credential.

```bash
docker compose up --build -d
docker compose ps
curl http://127.0.0.1:8000/health/ready
```

Publish an observation to Kafka using the local broker's console producer:

```bash
docker compose exec -T kafka /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server kafka:9092 --topic atlas.events
```

Paste one valid JSON observation on a single line and end input. Inspect the quality summary through the API. Prometheus runs at http://127.0.0.1:9090 and scrapes API and worker. OTLP traces are routed to an OpenTelemetry Collector (`docker compose logs otel`). Redis caches immutable event receipts. PostgreSQL persists observations and quarantine metadata.

## Tests

```bash
python -m unittest discover -s tests -v
coverage run --source=atlas -m unittest discover -s tests
coverage report -m
```

Read [architecture](docs/architecture.md) and [roadmap](docs/roadmap.md) for milestones and limits. The stack is deliberately development-only: no real recovery actions, production authentication, or high availability are enabled yet. Do not expose it to untrusted networks.
