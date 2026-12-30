from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from atlas.api import create_app
from atlas.config import Settings
from atlas.health import dependency_health
from atlas.pipeline import Pipeline
from atlas.quality import Observation, assess
from atlas.store import EventConflict, Store
from atlas.telemetry import Metrics, serve_metrics
from atlas.worker import process_message

def sample(**changes):
    return {"event_id": str(uuid4()), "pipeline": "orders",
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "records": 100, "invalid_records": 2, "latency_ms": 42.0, **changes}

class FakeMessage:
    def __init__(self, value, offset=0):
        self.payload, self.index = value, offset
    def topic(self): return "atlas.events"
    def partition(self): return 1
    def offset(self): return self.index
    def value(self): return self.payload

class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(database_url=f"sqlite:///{Path(self.temp.name) / 'atlas.db'}")
        self.store = Store(self.settings.database_url)
        self.store.initialize()
        self.metrics = Metrics()
        self.pipeline = Pipeline(self.store, self.metrics)

    def test_quality_valid_and_boundary(self):
        self.assertEqual(assess(Observation(**sample(invalid_records=5))), [])
        self.assertEqual(assess(Observation(**sample(records=0, invalid_records=0))), [])

    def test_quality_reasons(self):
        checks = [
            ({"invalid_records": 6}, "invalid_ratio_exceeded"),
            ({"invalid_records": -1}, "invalid_counts"),
            ({"records": -1}, "invalid_counts"),
            ({"records": None}, "missing_counts"),
            ({"latency_ms": None}, "missing_latency"),
            ({"latency_ms": -1}, "negative_latency"),
            ({"occurred_at": (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}, "future_timestamp"),
        ]
        for data, reason in checks:
            with self.subTest(reason=reason):
                self.assertIn(reason, assess(Observation(**sample(**data))))

    def test_invalid_schema(self):
        for data in [{"pipeline":"spaces not allowed"}, {"records":True},
                     {"latency_ms":float("inf")}, {"occurred_at":"2026-01-01T00:00:00"}, {"extra":1}]:
            with self.subTest(data=data), self.assertRaises(ValidationError):
                Observation(**sample(**data))

    def test_idempotent_and_conflict(self):
        data = sample()
        first = self.pipeline.ingest(Observation(**data))
        self.assertEqual(first["status"], "accepted")
        self.assertFalse(first["duplicate"])
        self.assertTrue(self.pipeline.ingest(Observation(**data))["duplicate"])
        with self.assertRaises(EventConflict):
            self.pipeline.ingest(Observation(**{**data, "records": 111}))
        self.assertEqual(self.store.summary()["accepted"], 1)
        self.assertEqual(self.pipeline.receipt(data["event_id"])["status"], "accepted")

    def test_timestamp_canonicalization(self):
        data = sample()
        self.pipeline.ingest(Observation(**data))
        offset = datetime.fromisoformat(data["occurred_at"]).astimezone(timezone(timedelta(hours=2)))
        self.assertTrue(self.pipeline.ingest(Observation(**{**data, "occurred_at": offset.isoformat()}))["duplicate"])

    def test_rejected_receipt_persists(self):
        event = Observation(**sample(invalid_records=20))
        result = self.pipeline.ingest(event)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(self.store.summary(), {"accepted":0,"rejected":1,"quarantined":0})
        second_store = Store(self.settings.database_url)
        self.assertEqual(second_store.receipt(str(event.event_id))["reasons"], ["invalid_ratio_exceeded"])

    def test_kafka_processing_and_quarantine(self):
        data = sample()
        valid = FakeMessage(json.dumps(data).encode(), 1)
        process_message(valid, self.pipeline)
        process_message(valid, self.pipeline)
        invalid = FakeMessage(b'not JSON', 2)
        process_message(invalid, self.pipeline)
        process_message(invalid, self.pipeline)
        conflict = FakeMessage(json.dumps({**data, "latency_ms": 3}).encode(), 3)
        process_message(conflict, self.pipeline)
        self.assertEqual(self.store.summary(), {"accepted":1,"rejected":0,"quarantined":2})

    def test_kafka_propagates_storage_failure(self):
        with patch.object(self.store, "record", side_effect=OSError("database unavailable")):
            with self.assertRaises(OSError):
                process_message(FakeMessage(json.dumps(sample()).encode()), self.pipeline)
        self.assertEqual(self.store.summary()["accepted"], 0)

    def test_http_end_to_end(self):
        with TestClient(create_app(self.settings)) as client:
            self.assertEqual(client.get("/health/live").status_code, 200)
            self.assertEqual(client.get("/health/ready").json()["checks"], {"database":"up"})
            data = sample()
            self.assertEqual(client.post("/v1/events", json=data).status_code, 201)
            self.assertEqual(client.post("/v1/events", json=data).status_code, 200)
            self.assertEqual(client.post("/v1/events", json={**data,"records":3}).status_code, 409)
            self.assertEqual(client.post("/v1/events", json={"pipeline":"invalid"}).status_code, 422)
            self.assertEqual(client.post("/v1/events", json=sample(invalid_records=30)).json()["status"],"rejected")
            self.assertEqual(client.get("/v1/events/"+data["event_id"]).json()["status"],"accepted")
            self.assertEqual(client.get("/v1/events/"+str(uuid4())).status_code,404)
            self.assertEqual(client.get("/v1/quality/summary").json(),{"accepted":1,"rejected":1,"quarantined":0})
            metrics = client.get("/metrics").text
            self.assertIn('atlas_events_total{outcome="accepted"} 1', metrics)
            self.assertIn('atlas_events_total{outcome="duplicate"} 1', metrics)
            self.assertIn('atlas_events_total{outcome="conflict"} 1', metrics)
            self.assertIn('atlas_http_requests_total{status_class="4xx"} 3',metrics)

    def test_readiness_failure(self):
        with TestClient(create_app(self.settings, self.store)) as client:
            with patch.object(self.store, "ping", side_effect=OSError()):
                self.assertEqual(client.get("/health/live").status_code,200)
                response = client.get("/health/ready")
                self.assertEqual(response.status_code,503)
                self.assertEqual(response.json()["checks"],{"database":"down"})

    def test_redis_cached_receipt_and_fallback(self):
        data = sample()
        self.pipeline.ingest(Observation(**data))
        expected = self.store.receipt(data["event_id"])
        pipeline = Pipeline(self.store, self.metrics, "redis://example")
        cache = Mock()
        cache.get.return_value = None
        with patch("atlas.pipeline.redis_client", return_value=cache):
            self.assertEqual(pipeline.receipt(data["event_id"]), expected)
            cache.setex.assert_called_once()
            cache.get.return_value = json.dumps(expected)
            self.assertEqual(pipeline.receipt(data["event_id"]), expected)
        with patch("atlas.pipeline.redis_client", side_effect=OSError()):
            self.assertEqual(pipeline.receipt(data["event_id"]), expected)

    def test_config(self):
        with patch.dict("os.environ", {"ATLAS_DATABASE_URL":"sqlite:///hello.db","ATLAS_KAFKA_TOPIC":"test"}):
            self.assertEqual(Settings.from_env().database_url, "sqlite:///hello.db")
            self.assertEqual(Settings.from_env().kafka_topic, "test")
        with self.assertRaises(ValueError): Store("unsupported")

    def test_metrics_worker_http(self):
        from urllib.request import urlopen
        server = serve_metrics(self.metrics, port=0)
        try:
            self.metrics.event("accepted")
            with urlopen(f"http://127.0.0.1:{server.server_port}/metrics", timeout=3) as response:
                self.assertIn(b'atlas_events_total{outcome="accepted"} 1', response.read())
        finally:
            server.shutdown()
            server.server_close()

if __name__ == "__main__":
    unittest.main()
