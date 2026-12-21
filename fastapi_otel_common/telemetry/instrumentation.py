"""Optional instrumentation for the database, outgoing HTTP calls and Celery.

Each one is switched on only when its package is installed
(``pip install fastapi_otel_common[tracing]``), so the trace that starts at the
gateway continues through SQL queries, HTTP calls and background tasks.
"""
import importlib
import sys
from typing import Any

from ..logging.logger import get_logger

logger = get_logger(__name__)

# name -> (module, instrumentor class)
_INSTRUMENTORS = {
    "sqlalchemy": ("opentelemetry.instrumentation.sqlalchemy", "SQLAlchemyInstrumentor"),
    "httpx": ("opentelemetry.instrumentation.httpx", "HTTPXClientInstrumentor"),
    "celery": ("opentelemetry.instrumentation.celery", "CeleryInstrumentor"),
}


def _instrument(name: str, **kwargs: Any) -> bool:
    module, cls = _INSTRUMENTORS[name]
    try:
        instrumentor = getattr(importlib.import_module(module), cls)()
    except ImportError:
        logger.debug(f"{name} tracing not installed; install fastapi_otel_common[tracing]")
        return False
    if not instrumentor.is_instrumented_by_opentelemetry:
        # Unsupported library versions are logged and skipped by the instrumentor itself.
        instrumentor.instrument(**kwargs)
    return instrumentor.is_instrumented_by_opentelemetry


def instrument_clients(*, celery: bool = False) -> None:
    """Trace SQLAlchemy queries and httpx calls; Celery too when ``celery=True``.

    The library's own engine is instrumented directly when it already exists. Engines
    created after this call are covered too; engines created earlier are not.
    """
    db = sys.modules.get("fastapi_otel_common.database.db")
    if db is not None:
        _instrument("sqlalchemy", engine=db.engine.sync_engine)
    else:
        _instrument("sqlalchemy")
    _instrument("httpx")
    if celery:
        _instrument("celery")


def setup_worker_telemetry(service_name: str = "worker") -> None:
    """Set up logs, traces and client tracing in a Celery worker process.

    Connect it to ``worker_process_init`` so every forked worker runs it::

        from celery.signals import worker_process_init
        worker_process_init.connect(lambda **_: setup_worker_telemetry("billing-worker"))
    """
    from ..logging.logger import setup_logger
    from .tracing import setup_tracer

    setup_logger(service_name)
    setup_tracer()
    instrument_clients(celery=True)
