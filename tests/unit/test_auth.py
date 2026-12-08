"""Unit tests for shared demo passcode verification and PyJWT bearer authentication."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from api.dependencies import get_db, get_settings
from api.main import create_app
from core.config import Settings

_PASSCODE = "promanage-demo-2026"
_JWT_SECRET = "test-jwt-signing-secret-at-least-32-chars"


def _dummy_db() -> Iterator[Any]:
    yield MagicMock()


def _auth_settings(
    *,
    passcode: str = _PASSCODE,
    jwt_secret: str = _JWT_SECRET,
    expire_minutes: int = 7 * 24 * 60,
) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url="",
        gemini_api_key=SecretStr(""),
        demo_access_token=SecretStr(passcode),
        jwt_secret_key=SecretStr(jwt_secret),
        jwt_expire_minutes=expire_minutes,
    )


def _client(settings: Settings) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_db] = _dummy_db
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_health_is_public_without_token_even_when_auth_configured() -> None:
    client = _client(_auth_settings())
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_verify_passcode_success_returns_7_day_jwt() -> None:
    settings = _auth_settings()
    client = _client(settings)

    resp = client.post("/auth/verify", json={"passcode": _PASSCODE})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 7 * 24 * 60 * 60

    decoded = jwt.decode(body["access_token"], _JWT_SECRET, algorithms=["HS256"])
    assert decoded["sub"] == "demo"
    assert decoded["exp"] - decoded["iat"] == 7 * 24 * 60 * 60


def test_verify_passcode_rejects_wrong_passcode_with_401() -> None:
    client = _client(_auth_settings())
    resp = client.post("/auth/verify", json={"passcode": "wrong-passcode"})
    assert resp.status_code == 401
    assert "Invalid demo passcode" in resp.json()["detail"]


def test_unconfigured_auth_fails_closed_with_503() -> None:
    client = _client(_auth_settings(passcode="", jwt_secret=""))
    assert client.post("/auth/verify", json={"passcode": _PASSCODE}).status_code == 503
    assert client.get("/auth/session").status_code == 503
    assert client.get("/brands/Spice%20Garden/attributes").status_code == 503


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/auth/session"),
        ("GET", "/review-intelligence/jobs/00000000-0000-0000-0000-000000000001"),
        ("GET", "/agent3/jobs/00000000-0000-0000-0000-000000000001"),
        ("GET", "/brands/Spice%20Garden/attributes"),
        ("GET", "/response/responses"),
        ("GET", "/response/gbp/locations"),
    ],
)
def test_protected_routes_reject_missing_token_401(method: str, path: str) -> None:
    client = _client(_auth_settings())
    resp = client.request(method, path)
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"] == "Bearer"


def test_valid_token_allows_protected_routes_and_session_check() -> None:
    client = _client(_auth_settings())
    token = client.post("/auth/verify", json={"passcode": _PASSCODE}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    session_resp = client.get("/auth/session", headers=headers)
    assert session_resp.status_code == 200
    assert session_resp.json()["authenticated"] is True

    gbp_resp = client.get("/response/gbp/locations", headers=headers)
    assert gbp_resp.status_code == 200


def test_invalid_signature_token_returns_401() -> None:
    client = _client(_auth_settings())
    now = datetime.now(UTC)
    exp = int((now + timedelta(days=1)).timestamp())
    bad_token = jwt.encode(
        {"sub": "demo", "iat": int(now.timestamp()), "exp": exp},
        "wrong-signing-secret-key-32-chars",
        algorithm="HS256",
    )
    resp = client.get("/auth/session", headers={"Authorization": f"Bearer {bad_token}"})
    assert resp.status_code == 401
    assert "Invalid authentication token" in resp.json()["detail"]


def test_expired_token_returns_401() -> None:
    client = _client(_auth_settings())
    past = datetime.now(UTC) - timedelta(minutes=5)
    expired_token = jwt.encode(
        {
            "sub": "demo",
            "iat": int((past - timedelta(days=7)).timestamp()),
            "exp": int(past.timestamp()),
        },
        _JWT_SECRET,
        algorithm="HS256",
    )
    resp = client.get("/auth/session", headers={"Authorization": f"Bearer {expired_token}"})
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"].lower()


def test_configurable_jwt_expiry_is_respected() -> None:
    client = _client(_auth_settings(expire_minutes=120))
    resp = client.post("/auth/verify", json={"passcode": _PASSCODE})
    assert resp.status_code == 200
    assert resp.json()["expires_in"] == 120 * 60
