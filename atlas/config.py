"""Environment-driven, local-first configuration."""
from dataclasses import dataclass
import os

@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///atlas.db"
    redis_url: str | None = None
    kafka_bootstrap: str | None = None
    kafka_topic: str = "atlas.events"
    kafka_group: str = "atlas-ingestion"
    otel_endpoint: str | None = None

    @classmethod
    def from_env(cls):
        return cls(
            database_url=os.getenv("ATLAS_DATABASE_URL", "sqlite:///atlas.db"),
            redis_url=os.getenv("ATLAS_REDIS_URL") or None,
            kafka_bootstrap=os.getenv("ATLAS_KAFKA_BOOTSTRAP") or None,
            kafka_topic=os.getenv("ATLAS_KAFKA_TOPIC", "atlas.events"),
            kafka_group=os.getenv("ATLAS_KAFKA_GROUP", "atlas-ingestion"),
            otel_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or None,
        )
