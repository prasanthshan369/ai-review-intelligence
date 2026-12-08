"""Shared demo passcode verification and PyJWT bearer-token authentication."""

import hmac
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import ExpiredSignatureError, InvalidTokenError

from api.dependencies import get_settings
from core.config import Settings

logger = logging.getLogger(__name__)

_JWT_ALGORITHM = "HS256"
_JWT_SUBJECT = "demo"
_BEARER_SCHEME = HTTPBearer(auto_error=False)


def _auth_secrets(settings: Settings) -> tuple[str, str]:
    passcode = settings.demo_access_token.get_secret_value().strip()
    jwt_secret = settings.jwt_secret_key.get_secret_value().strip()
    if not passcode or not jwt_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo authentication is not configured",
        )
    return passcode, jwt_secret


def verify_demo_passcode(passcode: str, settings: Settings) -> None:
    """Verify the shared demo passcode in constant time or raise 401/503."""
    expected, _ = _auth_secrets(settings)
    if not hmac.compare_digest(passcode.encode("utf-8"), expected.encode("utf-8")):
        logger.warning("Demo passcode verification failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid demo passcode",
        )


def create_demo_token(settings: Settings) -> tuple[str, int, datetime]:
    """Issue a signed HS256 JWT valid for `settings.jwt_expire_minutes`."""
    _, jwt_secret = _auth_secrets(settings)
    now = datetime.now(UTC)
    expires_delta = timedelta(minutes=settings.jwt_expire_minutes)
    expires_at = now + expires_delta
    payload: dict[str, object] = {
        "sub": _JWT_SUBJECT,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, jwt_secret, algorithm=_JWT_ALGORITHM)
    return token, int(expires_delta.total_seconds()), expires_at


def verify_demo_token(token: str, settings: Settings) -> datetime:
    """Validate an HS256 JWT and return its UTC expiration timestamp."""
    _, jwt_secret = _auth_secrets(settings)
    try:
        payload = jwt.decode(
            token,
            jwt_secret,
            algorithms=[_JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
    except ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please enter the demo passcode again.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("sub") != _JWT_SUBJECT:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return datetime.fromtimestamp(int(payload["exp"]), tz=UTC)


def require_demo_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_BEARER_SCHEME)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> datetime:
    """FastAPI dependency protecting application endpoints with demo JWT auth."""
    _auth_secrets(settings)
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_demo_token(credentials.credentials.strip(), settings)
