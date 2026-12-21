"""Configuration module for FastAPI OTEL Common.

Loads configuration from environment variables with sensible defaults.
"""
import logging
import os
import time
from typing import Any, Dict, List

import httpx

# Basic application configuration
APP_TITLE = os.getenv(
    "APP_TITLE", "Change Title using APP_TITLE environment variable"
)
APP_VERSION = os.getenv("APP_VERSION", "1.0")
DEBUG = os.getenv("DEBUG", "False").lower() in ("true", "1", "t")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
# "json" (one object per line, for collectors) or "console" (coloured, for development)
LOG_FORMAT = os.getenv("LOG_FORMAT", "json").lower()

# OIDC Configuration
# SSL verification for OIDC/Auth server calls (default: True)
SSL_VERIFY = os.getenv("SSL_VERIFY", "True").lower() in ("true", "1", "t")

# Discovery runs on first use of an endpoint setting below, never at import.
OIDC_DISCOVERY_URL = os.getenv("OIDC_DISCOVERY_URL") or (
    os.getenv("OIDC_ISSUER", "http://auth.com/realms/organization").rstrip("/")
    + "/.well-known/openid-configuration"
)
_OIDC_RETRY_SECONDS = 60
_oidc_state: Dict[str, Any] = {"at": None, "doc": {}}
_OIDC_ENDPOINTS = ("OIDC_ISSUER", "OIDC_JWKS_URI", "OIDC_TOKEN_URL", "OIDC_AUTH_URL")


def _oidc_document() -> Dict[str, Any]:
    """Discovery document, fetched once; a failed fetch is retried after a minute."""
    at, doc = _oidc_state["at"], _oidc_state["doc"]
    if at is not None and (doc or time.monotonic() - at < _OIDC_RETRY_SECONDS):
        return doc
    try:
        with httpx.Client(timeout=10.0, verify=SSL_VERIFY) as client:
            response = client.get(OIDC_DISCOVERY_URL)
            response.raise_for_status()
            doc = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as e:
        logging.warning(
            f"Failed to fetch OIDC discovery document from {OIDC_DISCOVERY_URL}: {e}. "
            "Using endpoints derived from OIDC_ISSUER."
        )
        doc = {}
    _oidc_state.update(at=time.monotonic(), doc=doc)
    return doc


def __getattr__(name: str) -> str:
    """Resolve OIDC_ISSUER, OIDC_JWKS_URI, OIDC_TOKEN_URL and OIDC_AUTH_URL on first access."""
    if name not in _OIDC_ENDPOINTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    doc = _oidc_document()
    issuer = doc.get("issuer", os.getenv("OIDC_ISSUER", "http://auth.com/realms/organization"))
    return {
        "OIDC_ISSUER": issuer,
        "OIDC_JWKS_URI": doc.get("jwks_uri", f"{issuer}/protocol/openid-connect/certs"),
        "OIDC_TOKEN_URL": doc.get("token_endpoint", f"{issuer}/protocol/openid-connect/token"),
        "OIDC_AUTH_URL": doc.get(
            "authorization_endpoint", f"{issuer}/protocol/openid-connect/auth"
        ),
    }[name]


OIDC_CLIENT_ID = os.getenv("OIDC_CLIENT_ID", "client_id")
OIDC_AUDIENCE = os.getenv("OIDC_AUDIENCE", "account")
# Accepted `aud` values: the comma-separated OIDC_AUDIENCE entries plus the client ID.
OIDC_AUDIENCES = [a.strip() for a in OIDC_AUDIENCE.split(",") if a.strip()] + [OIDC_CLIENT_ID]
if "account" in OIDC_AUDIENCES:
    logging.warning(
        "OIDC_AUDIENCE accepts 'account', so tokens issued for other realm clients are accepted. "
        "Add an audience mapper in the identity provider and set OIDC_AUDIENCE to this API."
    )
# Reject tokens whose `typ` claim is not "Bearer" (Keycloak ID tokens use "ID").
OIDC_REQUIRE_ACCESS_TOKEN = os.getenv("OIDC_REQUIRE_ACCESS_TOKEN", "False").lower() in ("true", "1", "t")
SWAGGER_CLIENT_ID = os.getenv("SWAGGER_CLIENT_ID", OIDC_CLIENT_ID)
ALLOWED_ORIGINS = [o.strip()
                   for o in os.getenv("ALLOWED_ORIGINS", "*").split(",")]
TOKEN_ALGORITHMS = [
    a.strip() for a in os.getenv("TOKEN_ALGORITHMS", "RS256").split(",")
]

# JWT token validation settings
# Leeway for clock skew between issuer and validator (in seconds)
JWT_LEEWAY = int(os.getenv("JWT_LEEWAY", "60"))

# Define API scopes you will require from tokens
SCOPES: Dict[str, str] = {
    "openid": "Request OpenID scope",
    "profile": "Request basic profile",
    "email": "Request email",
    "api:read": "Read access to the API",
    "api:write": "Write access to the API",
}
OIDC_USER_NAME_CLAIM = os.getenv("OIDC_USER_NAME_CLAIM", "preferred_username")
OIDC_USER_ID_CLAIM = os.getenv("OIDC_USER_ID_CLAIM", "company")

# Database configuration
# DB_TYPE can be 'postgresql' or 'sqlite' (default: postgresql)
DB_TYPE = os.getenv("DB_TYPE", "sqlite").lower()

DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "public")
DB_SCHEMA = os.getenv("DB_SCHEMA", "public")

# SQLite configuration (used when DB_TYPE=sqlite)
# Default: ./data/app.db (relative to project root)
SQLITE_DB_PATH = os.getenv("SQLITE_DB_PATH", "./data/app.db")

# --- Connection Pool Settings ---
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "3600"))  # In seconds
DB_POOL_TIMEOUT = int(os.getenv("DB_POOL_TIMEOUT", "30"))  # In seconds

ECHO_SQL = os.getenv("ECHO_SQL", "False").lower() in ("true", "1", "t")

# --- Middleware Configuration ---
# Enable/disable individual middleware components
ENABLE_REQUEST_ID_MIDDLEWARE = os.getenv("ENABLE_REQUEST_ID_MIDDLEWARE", "True").lower() in ("true", "1", "t")
ENABLE_SECURITY_HEADERS_MIDDLEWARE = os.getenv("ENABLE_SECURITY_HEADERS_MIDDLEWARE", "True").lower() in ("true", "1", "t")
ENABLE_LOGGING_MIDDLEWARE = os.getenv("ENABLE_LOGGING_MIDDLEWARE", "True").lower() in ("true", "1", "t")
ENABLE_RATE_LIMIT_MIDDLEWARE = os.getenv("ENABLE_RATE_LIMIT_MIDDLEWARE", "False").lower() in ("true", "1", "t")
ENABLE_OTEL_INSTRUMENTATION = os.getenv("ENABLE_OTEL_INSTRUMENTATION", "True").lower() in ("true", "1", "t")

# Rate limiting configuration (using slowapi)
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
RATE_LIMIT_PER_HOUR = int(os.getenv("RATE_LIMIT_PER_HOUR", "1000"))

# Rate limiter backend: 'memory' or 'redis'
RATE_LIMITER_BACKEND = os.getenv("RATE_LIMITER_BACKEND", "memory").lower()
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

# --- OpenTelemetry Metrics Configuration ---
ENABLE_OTEL_METRICS = os.getenv("ENABLE_OTEL_METRICS", "True").lower() in ("true", "1", "t")
OTEL_METRIC_EXPORT_INTERVAL = int(os.getenv("OTEL_METRIC_EXPORT_INTERVAL", "60000"))  # In milliseconds
