# Architecture

```mermaid
flowchart LR
    Client --> API[FastAPI]
    Producer --> Kafka
    Kafka --> Worker
    API --> Pipeline[Quality pipeline]
    Worker --> Pipeline
    Pipeline --> Ledger[(SQLite or PostgreSQL)]
    API --> Cache[(Redis immutable receipts)]
    API --> Prometheus
    Worker --> Prometheus
    API --> Collector[OTLP collector]
    Worker --> Collector
```

## Boundaries

- The observation contract covers a pipeline identifier, UTC-normalized timestamp, record counts and latency. It does not collect source data or credentials.
- Business-quality rejections are durable. A UUID and canonical payload fingerprint prevent accidental overwrite and duplicate counting.
- Kafka ingestion acknowledges offsets synchronously only after durable processing. Invalid envelopes or conflicting IDs are quarantined by topic/partition/offset, without storing raw messages.
- Delivery is at least once with idempotent ledger insertion, not transactional exactly once across Kafka and PostgreSQL. Quarantine is metadata only; replay requires source retention.
- Traces use OTLP when configured. The HTTP metric labels are bounded; outcomes have fixed labels and no event identifiers. Logging contains operational metadata, not request payloads.
- Readiness checks database, cache and configured Kafka topic. Liveness reports process availability independently.
- All exposed Compose ports bind to localhost. Local plaintext transport is not production-ready. No autonomous remediation of real infrastructure runs in this milestone.

## Verification scope

Local tests use SQLite and the real FastAPI app plus fake Kafka messages. The Docker and external service configurations require a Docker-capable environment for live integration verification.

## Intelligence and digital twin

```mermaid
flowchart LR
    Ledger --> Forecast[Latency detector and forecast]
    Scenario[Validated synthetic scenario] --> Monitor[Monitor agent]
    Monitor --> Diagnose[Diagnosis agent]
    Diagnose --> Plan[Planning agent]
    Plan --> Recovery[Policy and recovery agent]
    Recovery --> Verify[Postcondition check]
    Verify --> Result[Simulated outcome or rollback]
```

The four deterministic agents are LangGraph state nodes, not LLM calls.
The twin receives bounded synthetic service state and an optional outage or surge.
It simulates dependency availability and latency; it does not represent calibrated
production behavior. The recovery agent copies state, checks the allowlist,
requires explicit simulated approval for scaling, and reverts when the target
does not improve or another service regresses. No live infrastructure adapters
are enabled. No actual operator authorization or durable workflow checkpoints
are implemented yet. The read-only pipeline endpoint uses accepted observations
from the durable ledger, excluding the current observation from the detector baseline.
Predictions use observation index rather than wall-clock time; the reported MAE is
an in-sample residual measure. No certainty or causal proof is claimed.


## Command center

```mermaid
flowchart LR
    Operator --> UI[Next.js dashboard]
    UI --> Proxy[Allowlisted server-side API proxy]
    Proxy --> API[FastAPI]
    API --> Ledger[(Observation ledger)]
    API --> Intelligence[Detector and forecast]
    API --> Twin[Synthetic recovery graph]
    UI --> Copilot[Local evidence summary]
```

The browser consumes only dashboard-relative routes. The proxy uses a server-side
backend URL, bounded JSON requests, a timeout and a route/method allowlist. It
does not forward user-supplied destinations or credentials. The frontend displays
backend evidence without fabricating data and distinguishes unavailable data from
successful results. The copilot uses deterministic summaries of fetched responses,
not a hosted LLM. It cannot execute recovery commands. The twin controls only
synthetic state; approval buttons are not authenticated operator authorization.
Both servers must remain local until stage 12 security controls are implemented.
