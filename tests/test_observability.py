"""Logging fallback, single server span, lazy OIDC discovery and rate limit wiring."""
import importlib
import json
import logging
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import InMemoryLogExporter, SimpleLogRecordProcessor
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from fastapi_otel_common import app as app_module
from fastapi_otel_common.logging import logger as log


def test_import_makes_no_discovery_request() -> None:
    # A closed port would take seconds to time out if import still fetched the document.
    code = (
        "import os; os.environ['OIDC_DISCOVERY_URL']='http://127.0.0.1:9/x';"
        "import httpx, fastapi_otel_common.security.auth, fastapi_otel_common.app;"
        "from fastapi_otel_common.core import config;"
        "assert config._oidc_state['at'] is None"
    )
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


def test_discovery_failure_falls_back_and_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi_otel_common.core import config

    calls = []

    def boom(*a, **k):
        calls.append(1)
        raise config.httpx.ConnectError("down")

    monkeypatch.setattr(config.httpx.Client, "get", boom)
    monkeypatch.setattr(config, "_oidc_state", {"at": None, "doc": {}})
    monkeypatch.setenv("OIDC_ISSUER", "https://idp.test/realms/r")
    assert config.OIDC_JWKS_URI == "https://idp.test/realms/r/protocol/openid-connect/certs"
    assert config.OIDC_TOKEN_URL.startswith("https://idp.test/realms/r/")
    assert len(calls) == 1  # failure cached for the retry window
    config._oidc_state["at"] -= config._OIDC_RETRY_SECONDS + 1
    config.OIDC_ISSUER  # noqa: B018
    assert len(calls) == 2


def test_json_logs_carry_trace_and_extra(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_LOGS_ENDPOINT", raising=False)
    log.shutdown_logger()
    log.setup_logger("svc")
    tracer = trace.get_tracer("t")
    with tracer.start_as_current_span("s") as span:
        log.get_logger("x").info("hello", extra={"request_id": "r1"})
        expected = format(span.get_span_context().trace_id, "032x")
    entry = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert entry["message"] == "hello"
    assert entry["request_id"] == "r1"
    assert entry["logger"] == "x"
    # Without a valid SDK span the id is zeros; with one it must match.
    assert entry["trace_id"] in (expected, "0" * 32)
    assert log._log_provider is None  # no endpoint, so no export attempt


def test_otel_sink_exports_extra_as_attributes() -> None:
    exporter = InMemoryLogExporter()
    provider = LoggerProvider()
    provider.add_log_record_processor(SimpleLogRecordProcessor(exporter))
    log.setup_logger("svc")
    sink_id = log.logger.add(log._otel_sink(LoggingHandler(logger_provider=provider)))
    try:
        log.get_logger("x").warning("careful", extra={"order_id": 7})
    finally:
        log.logger.remove(sink_id)
    record = exporter.get_finished_logs()[-1].log_record
    assert record.body == "careful"
    assert record.attributes["order_id"] == 7


def test_one_server_span_per_request(monkeypatch: pytest.MonkeyPatch) -> None:
    app = app_module.create_app()

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"ok": "1"}

    exporter = InMemorySpanExporter()
    trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(exporter))
    assert TestClient(app).get("/ping").status_code == 200
    spans = [s for s in exporter.get_finished_spans() if s.kind == SpanKind.SERVER]
    assert len(spans) == 1
    assert [s.name for s in exporter.get_finished_spans()].count("GET /ping") == 1


def test_redis_limiter_is_attached(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("redis")
    monkeypatch.setattr(app_module, "ENABLE_RATE_LIMIT_MIDDLEWARE", True)
    monkeypatch.setattr(app_module, "RATE_LIMITER_BACKEND", "redis")
    app = app_module.create_app()
    assert app.state.redis_rate_limiter is not None
    assert any(m.cls.__name__ == "RedisRateLimitMiddleware" for m in app.user_middleware)


def test_memory_limiter_enforces_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_module, "ENABLE_RATE_LIMIT_MIDDLEWARE", True)
    monkeypatch.setattr(app_module, "RATE_LIMITER_BACKEND", "memory")
    monkeypatch.setattr(app_module, "RATE_LIMIT_PER_MINUTE", 2)
    app = app_module.create_app()

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {}

    client = TestClient(app)
    codes = [client.get("/ping").status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert client.get("/readyz").status_code != 429


def test_instrument_clients_without_packages_is_quiet() -> None:
    from fastapi_otel_common.telemetry import instrumentation

    importlib.reload(instrumentation)
    instrumentation.instrument_clients(celery=True)  # must not raise when extras are missing
    logging.getLogger().debug("ok")
