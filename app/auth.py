from fastapi import HTTPException, Depends
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from app.profile_store import USER_PROFILES

security = HTTPBearer()


def get_current_token(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials

    if token not in USER_PROFILES:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired user token"
        )

    return token