"""Shared ingestion service for HTTP and Kafka."""
from datetime import timezone
import hashlib
import json
from .quality import Observation, assess
from .store import EventConflict
from .telemetry import log_event
from .health import redis_client

class Pipeline:
    def __init__(self, store, metrics, redis_url=None):
        self.store = store
        self.metrics = metrics
        self.redis_url = redis_url

    def ingest(self, event: Observation):
        row = event.model_dump(mode="json")
        row["occurred_at"] = event.occurred_at.astimezone(timezone.utc).isoformat()
        row["fingerprint"] = hashlib.sha256(json.dumps(row, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        row["reasons"] = assess(event)
        row["status"] = "rejected" if row["reasons"] else "accepted"
        try:
            result = self.store.record(row)
        except EventConflict:
            self.metrics.event("conflict")
            raise
        self.metrics.event("duplicate" if result["duplicate"] else result["status"])
        log_event("observation_processed", event_id=result["event_id"], status=result["status"],
                  duplicate=result["duplicate"], reasons=result["reasons"])
        return result

    def receipt(self, event_id):
        # Cache only immutable receipts. PostgreSQL/SQLite remains authoritative.
        client = None
        key = f"atlas:receipt:v1:{event_id}"
        try:
            if self.redis_url:
                client = redis_client(self.redis_url)
                cached = client.get(key)
                if cached:
                    return json.loads(cached)
        except Exception:
            log_event("cache_read_failed")
        finally:
            if client is not None:
                client.close()
        result = self.store.receipt(event_id)
        if result is not None and self.redis_url:
            client = None
            try:
                client = redis_client(self.redis_url)
                client.setex(key, 60, json.dumps(result))
            except Exception:
                log_event("cache_write_failed")
            finally:
                if client is not None:
                    client.close()
        return result
