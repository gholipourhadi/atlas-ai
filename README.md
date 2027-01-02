# ATLAS AI — Autonomous Self-Healing Data Infrastructure

> Detect. Diagnose. Heal. Evolve.

ATLAS is a local-first infrastructure observability and recovery project. The current development milestone provides durable pipeline-event ingestion, quality checks, health probes, and telemetry. It also provides an explainable latency detector and forecast, a dependency-based diagnosis graph, and a LangGraph-powered digital twin for safe simulated recovery, plus a responsive Next.js command center and evidence-based operations copilot. No real infrastructure is modified.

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

## Intelligence and safe recovery demo

The read-only pipeline intelligence API uses up to 500 accepted latency observations,
in timestamp order. It estimates a robust baseline without the latest sample and
forecasts subsequent observation indices using a linear trend. At least eight
historical samples are required for detection; forecasts require eight total samples.
Forecast residual MAE is in-sample, not a calibrated uncertainty interval.

```bash
curl 'http://127.0.0.1:8000/v1/intelligence/pipelines/orders?horizon=3&threshold=250'
curl -X POST http://127.0.0.1:8000/v1/twin/scenarios \
  -H 'Content-Type: application/json' --data-binary @examples/outage.json
```

The example injects an outage into a synthetic database, propagates the effect to
its dependent ingestion service, ranks a root-cause hypothesis, and proposes a
simulated restart. The graph returns before/after health, forecasts, plan, and
recovery status. A simulated load surge may propose capacity scaling; the default
is approval-required. Set `approve_simulated_scale: true` only to exercise the
approval branch in this synthetic scenario. That field is **not** authenticated
human approval for real operations. Only two simulated actions are allowlisted;
failed postconditions roll back to the original synthetic state. The API does not
execute shell commands, manage real services, or connect to a hosted LLM.

## Command center (stage 11)

With the API running locally, open a second terminal at the repository root.
Requires Node.js 20.9+ (tested with Node.js 24).

```bash
cd dashboard
npm ci
npm run dev
```

Open http://127.0.0.1:3000. The dark responsive UI exposes real readiness and
quality counts, pipeline anomaly detection and latency forecasts, synthetic
outage/surge scenarios, and the explicit simulated scaling approval branch.
The copilot answers questions using the latest fetched evidence; it is a
deterministic local assistant, not a generative LLM. No external API key is needed.
Set the server-side `ATLAS_API_URL` in `dashboard/.env.local` if using a different
local backend URL. The dashboard routes proxy only allowlisted API paths.
Run only on localhost until authentication and authorization are implemented.

```bash
npm test
npm run typecheck
npm run build
```

An optional smoke test (`node tests/smoke.mjs`) expects a disposable local API
database at port 18000 and a dashboard at port 13000; it inserts synthetic data.
Never point this test at production.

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

On January 2, 2027, 33 tests passed locally on Python 3.12 with LangGraph 1.3.6; measured statement coverage was 88% (505/575). Live Docker services and production security are not part of this test result. The dashboard also passed five frontend tests, TypeScript checking, a production build, and the isolated localhost API smoke test on January 2, 2027. Browser-based visual testing remains pending.

Read [architecture](docs/architecture.md) and [roadmap](docs/roadmap.md) for milestones and limits. The stack is deliberately development-only: no real recovery actions, production authentication, or high availability are enabled yet. Do not expose it to untrusted networks.
