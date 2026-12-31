"""Read-only, robust statistical anomaly detection and causal hypotheses."""
from statistics import median
from math import isfinite

def detect(history, value, minimum=8, threshold=3.5):
    """Fit a robust location/scale model on historical observations only."""
    if minimum < 3 or threshold <= 0 or not isfinite(threshold):
        raise ValueError("Invalid detector configuration")
    if not isfinite(value) or any(not isfinite(x) for x in history):
        raise ValueError("Non-finite observation")
    if len(history) < minimum:
        return {"status": "insufficient_history", "score": None}
    center = median(history)
    mad = median(abs(x-center) for x in history)
    scale = max(1.4826 * mad, abs(center)*0.01, 1e-9)
    score = abs(value-center)/scale
    return {"status": "anomaly" if score >= threshold else "normal",
            "score": score, "baseline": center, "scale": scale}

def diagnose(dependencies, anomalies):
    """Rank observed upstream anomalies; edges point from consumer to dependency.
    Cycles are tolerated; hypotheses are not proof of causation.
    """
    nodes = set(dependencies) | set(anomalies)
    for upstream in dependencies.values():
        nodes.update(upstream)
    def ancestors(node):
        seen = {node}
        pending = list(dependencies.get(node, ()))
        while pending:
            item = pending.pop()
            if item not in seen:
                seen.add(item)
                pending.extend(dependencies.get(item, ()))
        return seen - {node}
    upstream = {n: ancestors(n) for n in nodes}
    affected = set(anomalies)
    results = []
    for node in sorted(affected):
        downstream = sorted(n for n in affected-{node} if node in upstream[n])
        competing = sorted(upstream[node] & affected)
        results.append({"candidate": node, "affected_downstream": downstream,
                        "anomalous_upstream": competing,
                        "score": len(downstream)/(1+len(competing)),
                        "interpretation": "hypothesis_only"})
    return sorted(results, key=lambda x: (-x["score"], x["candidate"]))
