"""Isolated digital twin. No infrastructure credentials, sockets, or shell calls."""
from copy import deepcopy
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


Name = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")]
Latency = Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]


class Service(BaseModel):
    model_config = ConfigDict(extra="forbid")
    healthy: bool = True
    load: int = Field(default=20, ge=0, le=1000)
    capacity: int = Field(default=100, ge=1, le=1000)
    history: list[Latency] = Field(default_factory=list, max_length=500)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    services: dict[Name, Service] = Field(min_length=1, max_length=32)
    dependencies: dict[Name, list[Name]] = Field(default_factory=dict, max_length=32)
    fault: Literal["none", "outage", "surge"] = "none"
    target: Name | None = None
    surge: int = Field(default=100, ge=1, le=1000)
    approve_simulated_scale: bool = False

    @model_validator(mode="after")
    def check_references(self):
        names = set(self.services)
        if self.fault != "none" and self.target not in names:
            raise ValueError("Fault target must be an existing simulated service")
        for consumer, upstream in self.dependencies.items():
            if consumer not in names or not set(upstream) <= names or len(upstream) > 32:
                raise ValueError("Invalid dependency reference")
        return self


def inject(scenario: Scenario):
    services = {name: service.model_dump() for name, service in scenario.services.items()}
    if scenario.fault == "outage":
        services[scenario.target]["healthy"] = False
    elif scenario.fault == "surge":
        service = services[scenario.target]
        service["load"] = min(1000, service["load"] + scenario.surge)
    return services


def measure(services, dependencies):
    """Synthetic latency model, propagating unavailable upstream dependencies."""
    def available(name):
        pending, seen = [name], set()
        while pending:
            node = pending.pop()
            if node in seen:
                continue
            seen.add(node)
            if not services[node]["healthy"]:
                return False
            pending.extend(dependencies.get(node, []))
        return True

    return {name: {"available": available(name),
                   "latency_ms": (20.0 + 80.0 * svc["load"] / svc["capacity"]
                                  if available(name) else 5000.0)}
            for name, svc in services.items()}


def plan(services, candidates):
    if not candidates:
        return {"action": "none", "target": None, "risk": "none"}
    # Preserve diagnostic rank, but skip hypotheses with no direct simulated fault.
    # A statistical anomaly alone never authorizes a recovery operation.
    for candidate in candidates:
        target = candidate["candidate"]
        svc = services[target]
        if not svc["healthy"]:
            return {"action": "restart_simulated", "target": target, "risk": "low"}
        if svc["load"] > svc["capacity"]:
            return {"action": "scale_simulated", "target": target, "risk": "approval"}
    return {"action": "none", "target": candidates[0]["candidate"], "risk": "none"}


def recover(services, dependencies, proposal, approved=False):
    """Allowlisted, reversible operations only on copied synthetic state."""
    before = deepcopy(services)
    result = {"status": "no_action", "services": before}
    action, target = proposal["action"], proposal["target"]
    if action == "none":
        return result
    if action not in {"restart_simulated", "scale_simulated"} or target not in before:
        return {**result, "status": "denied"}
    # Derive approval from the action, not the supplied risk label.
    if action == "scale_simulated" and not approved:
        return {**result, "status": "approval_required"}
    after = deepcopy(before)
    if action == "restart_simulated":
        after[target]["healthy"] = True
    else:
        after[target]["capacity"] = min(1000, max(after[target]["capacity"] * 2,
                                                    after[target]["load"]))
    old, new = measure(before, dependencies), measure(after, dependencies)
    if (not new[target]["available"] or new[target]["latency_ms"] >= old[target]["latency_ms"]
            or any(new[n]["latency_ms"] > old[n]["latency_ms"] for n in old)):
        return {**result, "status": "rolled_back"}
    return {"status": "recovered", "services": after}
