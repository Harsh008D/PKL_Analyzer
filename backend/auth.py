"""
JWT auth for the KabaddiIQ API.
Validates Supabase-issued tokens and pulls out user identity/role.
"""
import os
import logging
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt

logger = logging.getLogger(__name__)
security = HTTPBearer(auto_error=False)

SUPABASE_JWT_SECRET = os.environ.get("SUPABASE_JWT_SECRET", "")


def decode_jwt_claims(token: str) -> dict:
    """Decode and validate a Supabase JWT token. Returns claims dict."""
    payload = jwt.decode(
        token,
        SUPABASE_JWT_SECRET,
        algorithms=["HS256"],
        audience="authenticated",
    )
    user_metadata = payload.get("user_metadata") or {}
    return {
        "user_id": payload["sub"],
        "role": user_metadata.get("role"),
        "player_id": user_metadata.get("player_id"),
        "team_id": user_metadata.get("team_id"),
        "team_name": user_metadata.get("team_name"),
    }


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """FastAPI dependency — validates Bearer JWT and returns user claims."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    if not SUPABASE_JWT_SECRET:
        logger.warning("SUPABASE_JWT_SECRET not set — skipping JWT validation")
        return {"user_id": None, "role": None, "player_id": None, "team_id": None}

    try:
        return decode_jwt_claims(credentials.credentials)
    except jwt.ExpiredSignatureError:
        logger.warning("Expired JWT token received")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.InvalidTokenError as e:
        logger.warning("Invalid JWT token: %s", e)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except Exception as e:
        logger.error("Auth middleware error: %s", e)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication failed")


async def require_coach(user: dict = Depends(get_current_user)) -> dict:
    """FastAPI dependency — requires coach role."""
    if user.get("role") != "coach":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coach role required",
        )
    return user


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict | None:
    """FastAPI dependency — returns user if token present, else None (public endpoints)."""
    if not credentials or not SUPABASE_JWT_SECRET:
        return None
    try:
        return decode_jwt_claims(credentials.credentials)
    except Exception:
        return None
