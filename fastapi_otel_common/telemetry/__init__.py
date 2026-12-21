"""Telemetry module exports.

Provides OpenTelemetry tracing configuration.
"""
from .instrumentation import instrument_clients, setup_worker_telemetry
from .tracing import setup_tracer, tracer

__all__ = [
    "instrument_clients",
    "setup_tracer",
    "setup_worker_telemetry",
    "tracer",
]
