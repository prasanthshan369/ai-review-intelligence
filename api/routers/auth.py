"""Demo passcode verification and session check routes."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from api.auth import create_demo_token, require_demo_auth, verify_demo_passcode
from api.dependencies import get_settings
from api.schemas import AuthSessionResponse, PasscodeVerifyRequest, TokenResponse
from core.config import Settings

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/verify", response_model=TokenResponse)
def verify_passcode(
    body: PasscodeVerifyRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    """Verify the shared demo passcode and return a signed 7-day JWT."""
    verify_demo_passcode(body.passcode, settings)
    token, expires_in, expires_at = create_demo_token(settings)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        expires_at=expires_at,
    )


@router.get("/session", response_model=AuthSessionResponse)
def check_session(
    expires_at: Annotated[datetime, Depends(require_demo_auth)],
) -> AuthSessionResponse:
    """Confirm the caller's bearer JWT is valid and return its expiration time."""
    return AuthSessionResponse(authenticated=True, expires_at=expires_at)
