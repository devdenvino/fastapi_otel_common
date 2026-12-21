"""Logging configuration with OpenTelemetry and Loguru integration.

Provides structured logging with OTLP export capabilities and rich formatting.
"""
import inspect
import json
import logging
import os
import sys
import traceback
from functools import wraps
from typing import Any, Awaitable, Callable, Optional, TypeVar

from loguru import logger
from opentelemetry import trace as otel_trace
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource

from ..core.config import LOG_FORMAT, LOG_LEVEL

# Type variable for decorated function
F = TypeVar('F', bound=Callable[..., Awaitable[Any]])

class InterceptHandler(logging.Handler):
    """Logs from standard logging are redirected to Loguru."""
    def emit(self, record: logging.LogRecord) -> None:
        # Get corresponding Loguru level if it exists
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = str(record.levelno)

        # Find caller from where originated the logged message
        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())

_log_provider: Optional[LoggerProvider] = None


def _patch_record(record: dict) -> None:
    """Add trace context and service name to every record, whichever logger wrote it."""
    ctx = otel_trace.get_current_span().get_span_context()
    extra = record["extra"]
    extra["trace_id"] = format(ctx.trace_id, "032x") if ctx.is_valid else "0" * 32
    extra["span_id"] = format(ctx.span_id, "016x") if ctx.is_valid else "0" * 16
    extra["service"] = os.getenv("SERVICE_NAME", "changeme")


def _json_sink(message: Any) -> None:
    """Write one JSON object per line to stdout."""
    r = message.record
    entry = {
        "ts": r["time"].isoformat(),
        "level": r["level"].name,
        "logger": r["extra"].get("name", r["name"]),
        "message": r["message"],
        **{k: v for k, v in r["extra"].items() if k != "name"},
    }
    if r["exception"]:
        entry["exception"] = "".join(
            traceback.format_exception(
                r["exception"].type, r["exception"].value, r["exception"].traceback
            )
        )
    sys.stdout.write(json.dumps(entry, default=str) + "\n")
    sys.stdout.flush()


def _otel_sink(handler: logging.Handler) -> Callable[[Any], None]:
    """Forward loguru records to an OTel handler with ``extra`` fields as attributes."""

    def sink(message: Any) -> None:
        r = message.record
        exc = r["exception"]
        std = logging.LogRecord(
            name=r["extra"].get("name", r["name"]),
            level=r["level"].no,
            pathname=r["file"].path,
            lineno=r["line"],
            msg=r["message"],
            args=(),
            exc_info=(exc.type, exc.value, exc.traceback) if exc else None,
            func=r["function"],
        )
        for key, value in r["extra"].items():
            if key not in ("name", "trace_id", "span_id") and not hasattr(std, key):
                setattr(std, key, value if isinstance(value, (str, int, float, bool)) else str(value))
        handler.handle(std)

    return sink


def setup_logger(service_name: str = "my-service") -> Any:
    """Configure logging and return the loguru logger.

    Always writes to stdout (JSON lines, or coloured text when ``LOG_FORMAT=console``)
    with trace and span ids. Logs go to OTLP only when an endpoint is configured
    (``OTEL_EXPORTER_OTLP_LOGS_ENDPOINT`` or ``OTEL_EXPORTER_OTLP_ENDPOINT``).

    Args:
        service_name: Fallback service name when SERVICE_NAME is not set
    """
    global _log_provider
    service_name = os.getenv("SERVICE_NAME", service_name)
    os.environ.setdefault("SERVICE_NAME", service_name)
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_LOGS_ENDPOINT") or os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT"
    )

    logger.remove()
    logger.configure(patcher=_patch_record)

    if LOG_FORMAT == "console":
        logger.add(
            sys.stdout,
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <magenta>trace_id={extra[trace_id]}</magenta> - <level>{message}</level>",
            level=LOG_LEVEL,
            colorize=True,
        )
    else:
        logger.add(_json_sink, level=LOG_LEVEL)

    if _log_provider is not None:
        _log_provider.shutdown()
        _log_provider = None
    if endpoint:
        resource = Resource.create(
            attributes={
                "service.name": service_name,
                "service.version": os.getenv("SERVICE_VERSION", "1.0.0"),
            }
        )
        _log_provider = LoggerProvider(resource=resource)
        _log_provider.add_log_record_processor(
            BatchLogRecordProcessor(
                OTLPLogExporter(
                    endpoint=endpoint,
                    insecure=endpoint.startswith("http://"),
                    # Short, so an unreachable collector cannot stall shutdown.
                    timeout=int(os.getenv("OTEL_LOGS_EXPORT_TIMEOUT", "3000")) // 1000,
                )
            )
        )
        logger.add(_otel_sink(LoggingHandler(logger_provider=_log_provider)), level=LOG_LEVEL)

    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)
    for logger_name in ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi"):
        logging_logger = logging.getLogger(logger_name)
        logging_logger.handlers = [InterceptHandler()]
        logging_logger.propagate = False

    return logger


def shutdown_logger() -> None:
    """Stop OTLP log export, if it was started; shutdown sends what is still queued."""
    global _log_provider
    if _log_provider is not None:
        try:
            _log_provider.shutdown()
        finally:
            _log_provider = None


def get_logger(name: str) -> Any:
    """Get a logger instance. With Loguru, we typically just use the global logger,
    but we can bind the name for compatibility.
    
    Args:
        name: Name for the logger
        
    Returns:
        A logger instance bound with the name
    """
    class LoggerWrapper:
        def __init__(self, logger_instance: Any):
            self._logger = logger_instance

        def _log(self, level: str, msg: str, *args: Any, **kwargs: Any) -> None:
            extra = kwargs.pop("extra", {})
            log_instance = self._logger.bind(**extra).opt(depth=2)
            getattr(log_instance, level)(msg, *args, **kwargs)

        def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
            self._log("debug", msg, *args, **kwargs)

        def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
            self._log("info", msg, *args, **kwargs)

        def warning(self, msg: str, *args: Any, **kwargs: Any) -> None:
            self._log("warning", msg, *args, **kwargs)

        def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
            self._log("error", msg, *args, **kwargs)

        def critical(self, msg: str, *args: Any, **kwargs: Any) -> None:
            self._log("critical", msg, *args, **kwargs)

        def exception(self, msg: str, *args: Any, **kwargs: Any) -> None:
            self._log("exception", msg, *args, **kwargs)

        def bind(self, **kwargs: Any) -> "LoggerWrapper":
            return LoggerWrapper(self._logger.bind(**kwargs).opt(depth=2))

    return LoggerWrapper(logger.bind(name=name))


def async_log(logger_instance: Any, level: str, message: str) -> Callable[[F], F]:
    """Decorator to automatically log async function calls with arguments and results.
    
    Args:
        logger_instance: Logger instance to use (loguru logger or bound logger)
        level: Log level ('debug', 'info', 'warning', 'error')
        message: Log message template with {arg_name} placeholders
        
    Returns:
        Callable: Decorated function
    """
    def decorator(func: F) -> F:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Get the function's argument names and their values
            bound_args = inspect.signature(func).bind(*args, **kwargs)
            bound_args.apply_defaults()

            # Create a format dictionary from the bound arguments
            format_dict = {key: value for key, value in bound_args.arguments.items()}

            # Call the original function and get the result
            try:
                result = await func(*args, **kwargs)
                # Add the result to the format dictionary
                format_dict["result"] = result
                # Format and log the success message
                log_message = message.format(**format_dict)
                getattr(logger_instance, level.lower())(log_message)
                return result
            except Exception as e:
                # Log the exception if one occurs
                logger_instance.exception(f"Exception in {func.__name__}: {e}")
                raise

        return wrapper  # type: ignore

    return decorator
