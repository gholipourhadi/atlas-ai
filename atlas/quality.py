"""A small, versioned data-quality contract for pipeline observations."""
from datetime import datetime, timedelta, timezone
from uuid import UUID
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    event_id: UUID
    pipeline: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")
    occurred_at: AwareDatetime
    records: int | None = Field(default=None, strict=True, ge=-2147483648, le=2147483647)
    invalid_records: int | None = Field(default=None, strict=True, ge=-2147483648, le=2147483647)
    latency_ms: float | None = None

def assess(event: Observation, now: datetime | None = None) -> list[str]:
    now = now or datetime.now(timezone.utc)
    reasons = []
    if event.occurred_at > now + timedelta(minutes=5):
        reasons.append("future_timestamp")
    if event.records is None or event.invalid_records is None:
        reasons.append("missing_counts")
    elif not 0 <= event.invalid_records <= event.records:
        reasons.append("invalid_counts")
    elif event.records and event.invalid_records / event.records > 0.05:
        reasons.append("invalid_ratio_exceeded")
    if event.latency_ms is None:
        reasons.append("missing_latency")
    elif event.latency_ms < 0:
        reasons.append("negative_latency")
    return reasons
