##############################################################################
# api/dependencies/auth.py
#
# PURPOSE:
#   Optional Bearer-token guard for the two write endpoints.
#
# HOW IT WORKS:
#   - If TRIALGUARD_API_TOKEN (or the legacy MOSAIC_API_TOKEN) is empty, the
#     dependency allows the call. Local development and the public demo stay
#     open.
#   - If a token is configured, the caller must send
#     "Authorization: Bearer <token>". A missing or wrong token gets 401.
#   - The comparison uses secrets.compare_digest, so the check does not leak
#     timing information.
##############################################################################

import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config.settings import settings

bearer_scheme = HTTPBearer(auto_error=False)


async def require_api_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    """Reject the request unless it carries the configured Bearer token."""
    expected = (settings.trialguard_api_token or "").strip()
    if not expected:
        return

    token = credentials.credentials if credentials else ""
    if not token or not secrets.compare_digest(token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
