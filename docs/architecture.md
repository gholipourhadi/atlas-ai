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
- All exposed Compose ports bind to localhost. Local plaintext transport is not production-ready. No autonomous remediation runs in this milestone.

## Verification scope

Local tests use SQLite and the real FastAPI app plus fake Kafka messages. The Docker and external service configurations require a Docker-capable environment for live integration verification.
