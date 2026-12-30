"""Kafka consumer: persist before acknowledging; quarantine malformed envelopes."""
from contextlib import nullcontext
from pydantic import ValidationError
from .config import Settings
from .pipeline import Pipeline
from .quality import Observation
from .store import Store, EventConflict
from .telemetry import Metrics, configure_logging, configure_tracing, log_event, serve_metrics

def process_message(message, pipeline):
    key = f"{message.topic()}:{message.partition()}:{message.offset()}"
    try:
        event = Observation.model_validate_json(message.value())
        pipeline.ingest(event)
    except (ValidationError, EventConflict) as exc:
        reason = "invalid_envelope" if isinstance(exc, ValidationError) else "event_id_conflict"
        if pipeline.store.quarantine(key, reason):
            pipeline.metrics.event("quarantined")
        log_event("message_quarantined", reason=reason)
    # Caller commits only after this returns successfully.

def run():
    from confluent_kafka import Consumer
    settings = Settings.from_env()
    if not settings.kafka_bootstrap:
        raise RuntimeError("ATLAS_KAFKA_BOOTSTRAP must be configured")
    configure_logging()
    store = Store(settings.database_url)
    store.initialize()
    metrics = Metrics()
    pipeline = Pipeline(store, metrics, settings.redis_url)
    provider = configure_tracing(settings.otel_endpoint, "atlas-worker")
    tracer = provider.get_tracer("atlas.worker") if provider else None
    server = serve_metrics(metrics)
    consumer = Consumer({"bootstrap.servers": settings.kafka_bootstrap,
                         "group.id": settings.kafka_group, "auto.offset.reset": "earliest",
                         "enable.auto.commit": False, "enable.auto.offset.store": False})
    consumer.subscribe([settings.kafka_topic])
    try:
        while True:
            msg = consumer.poll(1)
            if msg is None:
                continue
            if msg.error():
                raise RuntimeError("Kafka consumer returned an error")
            with tracer.start_as_current_span("atlas.ingest") if tracer else nullcontext():
                process_message(msg, pipeline)
                consumer.commit(message=msg, asynchronous=False)
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()
        server.shutdown()
        server.server_close()
        if provider:
            provider.shutdown()

if __name__ == "__main__":
    run()
