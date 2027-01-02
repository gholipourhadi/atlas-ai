# Roadmap

| Stage | Goal | Milestone status |
|---|---|---|
| 1 | Foundation and architecture | Implemented |
| 2 | PostgreSQL, Redis, Kafka infrastructure | Configured; live container verification pending |
| 3 | Pipeline ingestion and quality | Implemented; local end-to-end testing |
| 4 | Observability | Implemented; external OTLP and Prometheus verification pending |
| 5 | ML anomaly detection | Robust median/MAD detector integrated into read-only pipeline API; local tests pass; operational validation pending |
| 6 | Root-cause analysis and dependency graph | Dependency-based RCA integrated into digital twin; tested locally; hypotheses, not causal proof |
| 7 | Multi-agent orchestration | Local deterministic LangGraph monitor/diagnose/plan/recover graph; tested |
| 8 | Safe, reversible healing | Simulation-only allowlist, approval gate, postcondition checks and rollback; live adapters/auth pending |
| 9 | Predictive intelligence | Linear latency forecast integrated into API/twin; tested on synthetic data; empirical calibration pending |
| 10 | Digital twin and chaos testing | Bounded synthetic outage/surge, dependency propagation and recovery tests |
| 11 | Command center and copilot | Next.js/TypeScript responsive command center; live API proxy; deterministic local evidence copilot; production auth pending |
| 12 | Security, CI/CD and production testing | Planned |
| 13 | Documentation, benchmarks and release | Planned |
