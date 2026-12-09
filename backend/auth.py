"""JWT sign-in: token handling, the middleware that guards every request, and role checks."""

import os
import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from users import Role, User, UserRepository

TOKEN_LIFETIME = timedelta(hours=12)
_ALGORITHM = "HS256"
_MIN_SECRET_LENGTH = 32
_SECRET_FILE = Path(".jwt-secret")

# Everything else needs a valid token. The docs pages describe the API but hold no data.
_PUBLIC = {
    ("POST", "/auth/login"),
    ("GET", "/docs"),
    ("GET", "/docs/oauth2-redirect"),
    ("GET", "/redoc"),
    ("GET", "/openapi.json"),
}


def load_secret() -> str:
    """Use JWT_SECRET when set. Otherwise create a random key once and keep it in a local file."""
    if secret := os.environ.get("JWT_SECRET"):
        if len(secret) < _MIN_SECRET_LENGTH:
            raise RuntimeError(f"JWT_SECRET must be at least {_MIN_SECRET_LENGTH} characters")
        return secret
    try:
        descriptor = os.open(_SECRET_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        secret = _SECRET_FILE.read_text().strip()
        if len(secret) < _MIN_SECRET_LENGTH:
            raise RuntimeError(f"{_SECRET_FILE} is damaged; delete it to create a new key")
        return secret
    with os.fdopen(descriptor, "w") as file:
        secret = secrets.token_hex(32)
        file.write(secret)
    return secret


def create_token(user_id: int, token_version: int, secret: str) -> str:
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "ver": token_version, "iat": now, "exp": now + TOKEN_LIFETIME}
    return jwt.encode(claims, secret, algorithm=_ALGORITHM)


def _user_for_token(token: str, secret: str, users: UserRepository) -> User | None:
    try:
        claims = jwt.decode(
            token, secret, algorithms=[_ALGORITHM], options={"require": ["sub", "ver", "exp"]}
        )
        return users.get_session_user(int(claims["sub"]), claims["ver"])
    except (jwt.InvalidTokenError, ValueError):
        return None


async def require_valid_token(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Top-level middleware: no route runs without a valid token, apart from the public ones."""
    if (request.method, request.url.path) in _PUBLIC:
        return await call_next(request)

    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    user = None
    if scheme.lower() == "bearer" and token:
        # Loaded on every request, so a changed role or allocation applies immediately.
        user = await run_in_threadpool(
            _user_for_token, token.strip(), request.state.jwt_secret, request.state.user_repository
        )
    if user is None:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Sign in to continue"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    request.state.user = user
    return await call_next(request)


def get_current_user(request: Request) -> User:
    return request.state.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> None:
    if user.role != Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an admin can do this")


def require_restaurant_access(restaurant_id: int, user: CurrentUser) -> None:
    """Captains get the same answer for an unallocated restaurant as for one that doesn't exist."""
    if not user.can_access_restaurant(restaurant_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
