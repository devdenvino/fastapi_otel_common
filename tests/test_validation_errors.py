"""A custom validator error must come back as a 422, not a 500."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, field_validator

from fastapi_otel_common.app import _setup_exception_handlers


class Body(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def _no_spaces(cls, v: str) -> str:
        if " " in v:
            raise ValueError("no spaces allowed")
        return v


def test_custom_validator_error_is_422() -> None:
    app = FastAPI()
    _setup_exception_handlers(app)

    @app.post("/x")
    def x(body: Body) -> dict:
        return {}

    r = TestClient(app).post("/x", json={"name": "a b"})
    assert r.status_code == 422
    assert "no spaces allowed" in r.text
