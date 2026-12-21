"""Regression tests for token validation, metric labels and readiness output."""
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.testclient import TestClient

from fastapi_otel_common.core import config
from fastapi_otel_common.core.middleware import MetricsMiddleware
from fastapi_otel_common.routes import health
from fastapi_otel_common.security import auth

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ISSUER = "https://issuer.test/realms/r"


def make_token(aud: str = "my-api", typ: str = "Bearer") -> str:
    claims = {"iss": ISSUER, "aud": aud, "typ": typ, "preferred_username": "u", "exp": 2**31}
    return jwt.encode(claims, KEY, algorithm="RS256")


@pytest.fixture
def jwks(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Replace the JWKS client with one that returns the test public key."""
    factory = MagicMock()
    factory.return_value.get_signing_key_from_jwt.return_value.key = KEY.public_key()
    monkeypatch.setattr(auth, "PyJWKClient", factory)
    monkeypatch.setattr(auth, "_jwks_client", None, raising=False)
    # setitem, so undo removes the key and discovery stays lazy for later tests
    monkeypatch.setitem(config.__dict__, "OIDC_ISSUER", ISSUER)
    monkeypatch.setattr(auth, "OIDC_AUDIENCES", ["my-api", "other-api"])
    monkeypatch.setattr(auth, "OIDC_CLIENT_ID", "my-client", raising=False)
    monkeypatch.setattr(auth, "OIDC_REQUIRE_ACCESS_TOKEN", False, raising=False)
    return factory


@pytest.mark.parametrize("aud", ["my-api", "other-api"])
async def test_listed_audience_accepted(jwks: MagicMock, aud: str) -> None:
    assert await auth.validate_token_and_get_user(make_token(aud=aud)) is not None


@pytest.mark.parametrize("aud", ["someone-else"])
async def test_unlisted_audience_rejected(jwks: MagicMock, aud: str) -> None:
    with pytest.raises(HTTPException) as err:
        await auth.validate_token_and_get_user(make_token(aud=aud))
    assert err.value.status_code == 401


async def test_id_token_rejected_only_when_required(
    jwks: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = make_token(typ="ID")
    assert await auth.validate_token_and_get_user(token) is not None
    monkeypatch.setattr(auth, "OIDC_REQUIRE_ACCESS_TOKEN", True)
    with pytest.raises(HTTPException):
        await auth.validate_token_and_get_user(token)
    assert await auth.validate_token_and_get_user(make_token()) is not None


async def test_jwks_client_built_once(jwks: MagicMock) -> None:
    await auth.validate_token_and_get_user(make_token())
    await auth.validate_token_and_get_user(make_token())
    assert jwks.call_count == 1


def test_metrics_use_route_template() -> None:
    app = FastAPI()
    router = APIRouter()

    @router.get("/items/{item_id}")
    async def item(item_id: str) -> dict[str, str]:
        return {"id": item_id}

    app.include_router(router, prefix="/api")
    app.add_middleware(MetricsMiddleware)

    with patch("fastapi_otel_common.telemetry.tracing.http_request_counter") as counter:
        client = TestClient(app)
        client.get("/api/items/42")
        client.get("/nope/123")

    routes = [call.args[1]["http.route"] for call in counter.add.call_args_list]
    assert routes == ["/api/items/{item_id}", "unmatched"]


async def test_unreachable_idp_is_503_not_401(jwks: MagicMock) -> None:
    client = jwks.return_value
    client.get_signing_key_from_jwt.side_effect = jwt.PyJWKClientConnectionError("down")
    with pytest.raises(HTTPException) as err:
        await auth.validate_token_and_get_user(make_token())
    assert err.value.status_code == 503


@pytest.mark.parametrize(("db_status", "code"), [("healthy", 200), ("unhealthy", 503)])
def test_readyz_checks_only_database_and_hides_details(db_status: str, code: int) -> None:
    app = FastAPI()
    app.include_router(health.router)
    db = {"status": db_status, "host": "secret-host", "database": "d", "error": "boom"}

    with patch.object(health, "check_database", AsyncMock(return_value=db)):
        response = TestClient(app).get("/readyz")

    assert response.status_code == code
    assert response.json()["checks"] == {"database": {"status": db_status}}
