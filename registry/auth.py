from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from registry.config import get_settings

_bearer_scheme = HTTPBearer()


async def verify_bearer_token(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
) -> str:
    """Validate the bearer token against the configured secret.

    Returns the token string on success, raises 403 on mismatch.
    """
    settings = get_settings()
    if credentials.credentials != settings.REGISTRY_BEARER_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid bearer token",
        )
    return credentials.credentials


def verify_ws_token(token: str) -> bool:
    """Validate a token string for WebSocket connections (passed as query param)."""
    settings = get_settings()
    return token == settings.REGISTRY_BEARER_TOKEN
