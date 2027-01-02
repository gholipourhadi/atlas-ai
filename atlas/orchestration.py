"""Deterministic local LangGraph agents, never executing real recovery actions."""
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from .intelligence import detect, diagnose
from .forecast import forecast
from .twin import Scenario, inject, measure, plan, recover


class State(TypedDict, total=False):
    scenario: Scenario
    services: dict
    before: dict
    detections: dict
    forecasts: dict
    candidates: list
    proposal: dict
    recovery: dict
    after: dict


def monitor(state: State):
    scenario = state["scenario"]
    services = inject(scenario)
    before = measure(services, scenario.dependencies)
    detections = {}
    forecasts = {}
    for name, service in services.items():
        current = before[name]["latency_ms"]
        detections[name] = detect(service["history"], current)
        forecasts[name] = forecast((service["history"] + [current])[-500:])
    return {"services": services, "before": before, "detections": detections,
            "forecasts": forecasts}


def investigate(state: State):
    anomalies = [name for name, reading in state["before"].items()
                 if not reading["available"] or state["detections"][name]["status"] == "anomaly"
                 or state["services"][name]["load"] > state["services"][name]["capacity"]]
    return {"candidates": diagnose(state["scenario"].dependencies, anomalies)}


def propose(state: State):
    return {"proposal": plan(state["services"], state["candidates"])}


def execute(state: State):
    scenario = state["scenario"]
    result = recover(state["services"], scenario.dependencies, state["proposal"],
                     scenario.approve_simulated_scale)
    return {"recovery": result, "after": measure(result["services"], scenario.dependencies)}


def build_graph():
    graph = StateGraph(State)
    for name, node in (("monitor", monitor), ("investigate", investigate),
                       ("propose", propose), ("recover", execute)):
        graph.add_node(name, node)
    graph.add_edge(START, "monitor")
    graph.add_edge("monitor", "investigate")
    graph.add_edge("investigate", "propose")
    graph.add_edge("propose", "recover")
    graph.add_edge("recover", END)
    return graph.compile()


def run_scenario(scenario: Scenario):
    # Disable hosted tracing even if environment settings enable it.
    from langsmith import tracing_context
    with tracing_context(enabled=False):
        result = build_graph().invoke({"scenario": scenario})
    return {"mode": "simulation_only", "engine": "langgraph",
            **{key: result[key] for key in ("before", "detections", "forecasts",
                                            "candidates", "proposal", "recovery", "after")}}
