import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from atlas.api import create_app
from atlas.config import Settings
from atlas.forecast import forecast
from atlas.orchestration import run_scenario
from atlas.twin import Scenario, inject, measure, recover


def scenario(**kwargs):
    return Scenario(services={"db": {"history": [36] * 8}, "api": {"history": [36] * 8}},
                    dependencies={"api": ["db"]}, **kwargs)


class RecoveryTests(unittest.TestCase):
    def test_outage_and_dependency_recovery(self):
        spec = scenario(fault="outage", target="db")
        result = run_scenario(spec)
        self.assertEqual(result["engine"], "langgraph")
        self.assertEqual(result["mode"], "simulation_only")
        self.assertFalse(result["before"]["api"]["available"])
        self.assertEqual(result["candidates"][0]["candidate"], "db")
        self.assertEqual(result["proposal"]["action"], "restart_simulated")
        self.assertEqual(result["recovery"]["status"], "recovered")
        self.assertTrue(result["after"]["api"]["available"])
        self.assertTrue(spec.services["db"].healthy)

    def test_approval_and_scale(self):
        spec = scenario(fault="surge", target="db", surge=200)
        result = run_scenario(spec)
        self.assertEqual(result["recovery"]["status"], "approval_required")
        self.assertEqual(result["before"], result["after"])
        approved = spec.model_copy(update={"approve_simulated_scale": True})
        result = run_scenario(approved)
        self.assertEqual(result["recovery"]["status"], "recovered")
        self.assertLess(result["after"]["db"]["latency_ms"], result["before"]["db"]["latency_ms"])

    def test_unknown_action_and_rollback(self):
        state = inject(scenario())
        for action in ("arbitrary", "restart_simulated"):
            result = recover(state, {}, {"action": action, "target": "missing"})
            self.assertEqual(result["status"], "denied")
        result = recover(state, {}, {"action": "restart_simulated", "target": "db"})
        self.assertEqual(result["status"], "rolled_back")
        self.assertEqual(result["services"], state)
        result = recover(state, {}, {"action": "scale_simulated", "target": "db", "risk": "low"})
        self.assertEqual(result["status"], "approval_required")

    def test_no_action(self):
        result = run_scenario(scenario())
        self.assertEqual(result["recovery"]["status"], "no_action")
        self.assertEqual(result["before"], result["after"])

    def test_anomaly_without_recovery_candidate(self):
        spec = Scenario(services={"db": {"history": [1] * 8}})
        result = run_scenario(spec)
        self.assertEqual(result["detections"]["db"]["status"], "anomaly")
        self.assertEqual(result["proposal"]["action"], "none")

    def test_cycle_and_unavailable_upstream_rollback(self):
        spec = Scenario(services={"a": {"healthy": False}, "b": {"healthy": False}},
                        dependencies={"a": ["b"], "b": ["a"]})
        states = inject(spec)
        self.assertFalse(measure(states, spec.dependencies)["a"]["available"])
        result = recover(states, spec.dependencies, {"action": "restart_simulated", "target": "a"})
        self.assertEqual(result["status"], "rolled_back")
        self.assertEqual(result["services"], states)

    def test_validation(self):
        for kwargs in ({"fault": "outage"}, {"fault": "outage", "target": "missing"}):
            with self.assertRaises(ValidationError):
                scenario(**kwargs)
        with self.assertRaises(ValidationError):
            Scenario(services={"db": {}}, dependencies={"db": ["missing"]})
        with self.assertRaises(ValidationError):
            Scenario(services={"db": {"history": [float("nan")]}})
        with self.assertRaises(ValidationError):
            Scenario(services={"db": {"capacity": 0}})

    def test_non_actionable_hypothesis_does_not_block_independent_fault(self):
        spec = Scenario(services={"a": {"history": [1] * 8},
                                  "z": {"history": [36] * 8}},
                        fault="surge", target="z", surge=200)
        result = run_scenario(spec)
        self.assertEqual(result["candidates"][0]["candidate"], "a")
        self.assertEqual(result["proposal"]["target"], "z")
        self.assertEqual(result["recovery"]["status"], "approval_required")
        self.assertEqual(result["before"], result["after"])
        approved = spec.model_copy(update={"approve_simulated_scale": True})
        result = run_scenario(approved)
        self.assertEqual(result["recovery"]["status"], "recovered")
        self.assertEqual(result["before"]["a"], result["after"]["a"])

    def test_long_history_is_bounded(self):
        result = run_scenario(Scenario(services={"db": {"history": [36] * 500}}))
        self.assertEqual(result["forecasts"]["db"]["status"], "ready")


class ForecastTests(unittest.TestCase):
    def test_line_and_crossing(self):
        result = forecast([10 * i for i in range(1, 11)], 3, 125)
        self.assertEqual(result["predictions"], [110, 120, 130])
        self.assertTrue(result["threshold_crossing"])
        self.assertEqual(result["residual_mae"], 0)

    def test_decreasing_and_warmup(self):
        self.assertEqual(forecast([8, 7, 6, 5, 4, 3, 2, 1])["predictions"], [0, 0, 0])
        self.assertEqual(forecast([10] * 7)["status"], "insufficient_history")

    def test_invalid_inputs(self):
        for values, horizon, threshold in (([1]*8, 0, 5), ([1]*8, 1, 0),
                ([float("nan")]*8, 1, 10), ([-1]*8, 1, 10),
                ([1]*501, 1, 10), ([1e8]*8, 1, 10)):
            with self.subTest(values=values[:2]), self.assertRaises(ValueError):
                forecast(values, horizon, threshold)


class IntelligenceAPITests(unittest.TestCase):
    def test_pipeline_and_twin_http(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(database_url=f"sqlite:///{Path(directory) / 'atlas.db'}")
            with TestClient(create_app(settings)) as client:
                endpoint = "/v1/intelligence/pipelines/orders"
                self.assertEqual(client.get(endpoint).json()["forecast"]["status"], "insufficient_history")
                timestamp = datetime.now(timezone.utc) - timedelta(minutes=10)
                for i, latency in enumerate([10]*8 + [100]):
                    receipt = client.post("/v1/events", json={
                        "event_id": str(uuid4()), "pipeline": "orders",
                        "occurred_at": (timestamp + timedelta(seconds=i)).isoformat(),
                        "records": 100, "invalid_records": 0, "latency_ms": latency})
                    self.assertEqual(receipt.status_code, 201)
                report = client.get(endpoint+"?horizon=2").json()
                self.assertEqual(report["observations"], 9)
                self.assertEqual(report["detection"]["status"], "anomaly")
                self.assertEqual(len(report["forecast"]["predictions"]), 2)
                self.assertEqual(client.get(endpoint+"?limit=1").status_code, 422)
                result = client.post("/v1/twin/scenarios", json=scenario(fault="outage", target="db").model_dump())
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["recovery"]["status"], "recovered")
                self.assertEqual(client.post("/v1/twin/scenarios", json={"services":{}}).status_code, 422)

    def test_invalid_latency_forecast(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(database_url=f"sqlite:///{Path(directory) / 'atlas.db'}")
            with TestClient(create_app(settings)) as client:
                client.post("/v1/events", json={"event_id": str(uuid4()), "pipeline": "orders",
                    "occurred_at": datetime.now(timezone.utc).isoformat(),
                    "records": 1, "invalid_records": 0, "latency_ms": 1e7})
                self.assertEqual(client.get("/v1/intelligence/pipelines/orders").status_code, 422)
