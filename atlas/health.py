"""Probe configured dependencies with bounded connection timeouts."""
from .config import Settings
from .store import Store

def redis_client(url):
    from redis import Redis
    return Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)

def dependency_health(settings: Settings, store: Store):
    checks = {}
    try:
        checks["database"] = "up" if store.ping() else "down"
    except Exception:
        checks["database"] = "down"
    if settings.redis_url:
        client = None
        try:
            client = redis_client(settings.redis_url)
            checks["redis"] = "up" if client.ping() else "down"
        except Exception:
            checks["redis"] = "down"
        finally:
            if client is not None:
                client.close()
    if settings.kafka_bootstrap:
        try:
            from confluent_kafka.admin import AdminClient
            admin = AdminClient({"bootstrap.servers": settings.kafka_bootstrap,
                                 "socket.timeout.ms": 2000, "log_level": 0})
            md = admin.list_topics(timeout=2)
            topic = md.topics.get(settings.kafka_topic)
            checks["kafka"] = "up" if topic and topic.error is None else "down"
        except Exception:
            checks["kafka"] = "down"
    return checks
