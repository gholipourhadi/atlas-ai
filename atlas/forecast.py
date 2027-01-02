"""Small explainable forecast; samples are equally spaced observation indices."""
from math import isfinite
from statistics import mean


def forecast(values, horizon=3, threshold=250.0):
    """OLS trend and residual MAE (not a calibrated prediction interval)."""
    if not 1 <= horizon <= 24 or not isfinite(threshold) or threshold <= 0:
        raise ValueError("Invalid forecast configuration")
    if len(values) > 500 or any(not isfinite(y) or not 0 <= y <= 1_000_000 for y in values):
        raise ValueError("Invalid latency history")
    if len(values) < 8:
        return {"status": "insufficient_history", "predictions": []}
    n = len(values)
    xbar, ybar = (n - 1) / 2, mean(values)
    slope = sum((x - xbar) * (y - ybar) for x, y in enumerate(values)) / sum(
        (x - xbar) ** 2 for x in range(n))
    intercept = ybar - slope * xbar
    mae = mean(abs(y - (intercept + slope * x)) for x, y in enumerate(values))
    points = [max(0.0, intercept + slope * x) for x in range(n, n + horizon)]
    return {"status": "ready", "predictions": points, "slope": slope,
            "residual_mae": mae, "threshold": threshold,
            "threshold_crossing": any(y >= threshold for y in points),
            "units": "ms per observation", "method": "linear_trend"}
