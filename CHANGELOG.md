# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.2] - 2026-12-21
### Fixed
- A failing `field_validator` or `model_validator` returned a 500 instead of a 422: the error list carried the raw exception, which the JSON response could not encode.
## [0.3.1] - 2026-12-21
### Fixed
- `[tracing]` extra caps `sqlalchemy<2.1`: the SQLAlchemy instrumentor rejects 2.1 and logged an error on every start.
- `instrument_clients()` no longer reports a skipped instrumentor as active.
## [0.3.0] - 2026-12-21
### Changed (check before upgrading)
- `create_app()` now calls `setup_logger()`. stdout logs are JSON lines with `trace_id`, `span_id`, `service` and `extra` fields. `LOG_FORMAT=console` restores coloured text.
- logs go to OTLP only when `OTEL_EXPORTER_OTLP_LOGS_ENDPOINT` or `OTEL_EXPORTER_OTLP_ENDPOINT` is set. no localhost default.
- one server span per request (FastAPI instrumentation). `trace_exceptions_middleware` removed. `enduser.id` set only from a verified token.
- OIDC discovery runs on first use, not at import. failed fetch retried after 60 s.
- `OIDC_ISSUER`, `OIDC_JWKS_URI`, `OIDC_TOKEN_URL`, `OIDC_AUTH_URL` read as `config.<NAME>` (module attribute, resolved lazily). `from ...config import OIDC_ISSUER` still works but resolves at that import.
### Added
- `[tracing]` extra: SQLAlchemy and httpx spans in `create_app()`; `setup_worker_telemetry()` adds Celery for worker processes.
- `shutdown_logger()`.
### Fixed
- rate limiting enforced: Redis limiter attached (was never added), in-memory `RateLimitMiddleware` added when backend is `memory`.
- `setup_tracer()` / `setup_metrics()` no-op when already configured.
## [0.2.1] - 2026-12-21

### Fixed

- A fresh install no longer fails at import: `opentelemetry-sdk` is capped below 1.46, which removed `LoggingHandler`.
- A fresh install gets `greenlet` again: SQLAlchemy 2.1 installs it only with the `asyncio` extra.

## [0.2.0] - 2026-12-20

### Changed (check before upgrading)

- `OIDC_AUDIENCE` accepts a comma-separated list. `OIDC_CLIENT_ID` is still accepted as an audience.
- `/readyz` checks only the database and returns only its status. It no longer contacts the identity provider.
- A failure to fetch signing keys returns 503 instead of 401.
- The `http.route` metric label is now the route template (`unmatched` when no route matches). `http.server.active_requests` has no route label. Update dashboards that filter on raw paths.

### Added

- `OIDC_REQUIRE_ACCESS_TOKEN` (default off) rejects tokens whose `typ` claim is not `Bearer`. It will default to on in a later release.
- A startup warning when the `account` audience is accepted. It will be refused in a later release.

### Fixed

- Signing keys are cached per process instead of being fetched on every request, and the fetch no longer blocks the event loop.
- Migrations no longer print the database password.
- Removed unreachable code in `create_app`.

## [0.1.5] - 2026-02-12

### Fixed

- **SQL Injection Prevention**: Updated database adapters to use standard SQL double quotes (`"`) for schema names instead of single quotes or no quotes. This ensures correct handling of schema names with special characters and prevents potential SQL injection vulnerabilities in `search_path` configuration.
- **Logging**: Fixed stack depth calculation in `logger.bind()` to ensure correct file and line number information in logs when using bound loggers.
- **Migrations**: Improved Alembic configuration loading to gracefully handle missing or empty INI sections, preventing potential crashes during migration.

## [0.1.4] - 2026-02-04

### Fixed

- **Publication Workflow**: Fixed issue where only `app.py` was included in the published package.
  - Updated `pyproject.toml` to use automatic package discovery.
  - Switched GitHub Actions workflow to use `uv` for reproducible builds.
  - Aligned CI environment with local development environment.

## [0.1.3] - 2026-02-04

### Added

- **AI Agent Skills Support**: Added built-in skills for major AI agents.
  - **Google Antigravity**: Added `.agent/skills/fastapi-otel-common/SKILL.md` for agentic workflows.
  - **GitHub Copilot**: Added `.github/copilot-instructions.md` for tailored code completion.
  - **Skills CLI Integration**: Support for `npx skills add devdenvino/fastapi_otel_common`.
- **Logging with Loguru**: Integrated [Loguru](https://github.com/Delgan/loguru) for structured logging.
  - Colorized console output with automatic Trace/Span ID correlation.
  - Automatic OTLP export via OpenTelemetry.
  - Stack trace interception for `uvicorn`, `fastapi`, and standard `logging`.
  - Rich exception formatting and `async_log` decorator.
- **RBAC**: Integrated role-based access control.
  - `RequireRoles` (OR logic), `RequireAllRoles` (AND logic), and `RequireRolesComplex` for complex boolean logic.
  - Intelligent role extraction from Keycloak-format JWTs.
- **Dual-Token Swagger Support**: Swagger UI now supports both standard OAuth2 Auth Flow and manual ID Token (Bearer) entry.

### Changed

- **User Model**: Updated `UserBase` with `roles` dictionary and helper methods (`has_role`, `has_any_role`, `has_all_roles`).
- **Refactoring & Optimization**: Major code structure refactoring for improved readability and optimized middleware stack performance.

### Documentation

- New [AI Agent Skills Guide](docs/skills.md).
- New [Logging Guide](docs/logging.md) for Loguru features.
- New [RBAC Guide](docs/role-based-access-control.md) with advanced patterns.

## [0.1.1] - 2026-01-25

### Added

- **Shutdown Optimization**: Drastically improved application shutdown speed.
  - Added `OTEL_SHUTDOWN_TIMEOUT` (default: 3000ms).
  - Graceful handling of unreachable OTLP endpoints.
- **Improved Logging**: Enhanced startup and shutdown logs for better troubleshooting.

### Fixed

- Fixed indefinite hang on shutdown when OTLP collector was unreachable.
- **Multi-database support**: Added adapter pattern for scalable database support
  - SQLite support for development (zero configuration, no PostgreSQL needed)
  - MySQL/MariaDB support out of the box
  - Easy to add custom database types (Oracle, MSSQL, etc.)
  - `DatabaseAdapter` abstract base class for creating new adapters
  - `DatabaseAdapterFactory` for registering and creating adapters
  - New configuration: `DB_TYPE` (postgresql/sqlite/mysql)
  - New configuration: `SQLITE_DB_PATH` for SQLite database location
  - Included adapters: `PostgreSQLAdapter`, `SQLiteAdapter`, `MySQLAdapter`
  - Example for adding custom databases ([examples/example_custom_database.py](examples/example_custom_database.py))

### Changed

- **Database architecture**: Refactored database module to use adapter pattern instead of conditional logic
  - Cleaner code following SOLID principles (Open/Closed, Single Responsibility)
  - Database-specific logic is now isolated in adapter classes
  - Easier to maintain and extend with new database types
  - Zero performance impact (adapter created once at startup)
- **Dependencies**: Added `aiosqlite>=0.20.0` for SQLite async support
- **Optional dependencies**: Added `mysql` extra for MySQL support (`pip install fastapi_otel_common[mysql]`)

### Documentation

- Added [MULTI_DATABASE_ARCHITECTURE.md](docs/MULTI_DATABASE_ARCHITECTURE.md) explaining the adapter pattern
- Added [QUICKSTART_SQLITE.md](docs/QUICKSTART_SQLITE.md) for quick development setup
- Updated [database.md](docs/database.md) with multi-database configuration and examples
- Updated README.md with SQLite quick start example

### Fixed

- **Shutdown hang**: Fixed application hanging on shutdown when metrics export fails
  - Added proper OpenTelemetry provider shutdown in lifespan handler
  - Added `OTEL_METRIC_EXPORT_TIMEOUT` configuration (default: 5000ms)
  - Added timeout to metrics and trace exporters to prevent indefinite hangs
  - Added graceful error handling during shutdown to log warnings instead of blocking

### Changed

- **Telemetry shutdown**: Both tracer and meter providers are now properly shut down during application shutdown
- **Documentation**: Updated metrics documentation with shutdown troubleshooting section

## [0.1.0] - 2026-01-20

### Added

#### OpenTelemetry Metrics

- **Metrics support**: Added comprehensive OpenTelemetry Metrics with OTLP export
- **MetricsMiddleware**: Automatically collects HTTP request metrics
- **Standard metrics**: Request count, duration, size, and active requests histograms
- **Configuration**: `ENABLE_OTEL_METRICS` and `OTEL_METRIC_EXPORT_INTERVAL` environment variables
- **Documentation**: Complete metrics documentation with Prometheus/Grafana examples

#### Advanced Health Checks

- **Kubernetes probes**: Added `/healthz`, `/livez`, `/readyz`, and `/startupz` endpoints
- **Dependency checks**: Readiness probe validates database and OIDC provider connectivity
- **Startup tracking**: Startup probe indicates when application initialization is complete
- **Parallel checks**: Health checks run concurrently for fast response times
- **Documentation**: Comprehensive health check documentation with Kubernetes examples

#### Distributed Rate Limiting

- **Redis backend**: Added Redis-based rate limiting for multi-instance deployments
- **RedisRateLimiter**: Full async Redis rate limiter with automatic key expiration
- **RedisRateLimitMiddleware**: Drop-in replacement for memory-based rate limiting
- **Configuration**: `RATE_LIMITER_BACKEND` and `REDIS_URL` environment variables
- **Optional dependency**: Redis support via `pip install fastapi_otel_common[redis]`
- **Documentation**: Complete rate limiting guide with Redis setup and Kubernetes examples

#### Lifecycle Management

- **Lifespan context**: Added proper application startup/shutdown lifecycle
- **Resource cleanup**: Automatic cleanup of Redis connections and other resources
- **Startup initialization**: Marks startup complete for health checks
- **Graceful shutdown**: Clean resource disposal on application shutdown

#### Documentation

- **New docs**: Added `metrics.md`, `health-checks.md`, and `rate-limiting.md`
- **Updated README**: Refreshed feature list and quick start guide
- **Configuration examples**: Added comprehensive environment variable examples
- **Kubernetes examples**: Added deployment manifests for all features

### Changed

- **Middleware order**: Reordered middleware stack to optimize metrics collection
- **app.py**: Refactored to support lifespan context and conditional Redis initialization
- **config.py**: Added new configuration options for metrics and Redis
- **env.example**: Updated with all new configuration options

### Fixed

- **Import order**: Improved module organization in app.py
- **Type hints**: Enhanced type safety with Optional types for Redis

### Improved

- **Error handling**: Redis rate limiter fails open if Redis is unavailable
- **Performance**: Metrics middleware uses efficient metric recording
- **Health checks**: Run dependency checks in parallel for faster responses

## [0.0.2] - Previous Release

### Features

- OpenTelemetry tracing integration
- OIDC authentication support
- Security headers middleware
- Request ID tracking
- Logging middleware
- Database management with SQLAlchemy
- In-memory rate limiting

---

## Migration Guide: 0.0.2 → 0.1.0

### Breaking Changes

None! This is a backward-compatible release.

### New Optional Features

#### Enable Metrics (Recommended)

```bash
export ENABLE_OTEL_METRICS=true
export OTEL_METRIC_EXPORT_INTERVAL=60000
```

#### Use Redis Rate Limiting (Multi-Instance Deployments)

```bash
# Install Redis support
pip install fastapi_otel_common[redis]

# Configure
export ENABLE_RATE_LIMIT_MIDDLEWARE=true
export RATE_LIMITER_BACKEND=redis
export REDIS_URL=redis://localhost:6379
```

#### Health Checks

New endpoints are automatically available:

- `/healthz` - Liveness probe
- `/readyz` - Readiness probe (checks dependencies)
- `/startupz` - Startup probe

Update your Kubernetes manifests to use these probes.

### Deprecations

- `/health` endpoint is deprecated, use `/healthz` instead (both work for now)

### Recommendations

1. Enable metrics to gain visibility into request performance
2. Switch to Redis rate limiter if running multiple instances
3. Update health check endpoints to Kubernetes-standard paths
4. Review new documentation for best practices
