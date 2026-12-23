"""Request dependencies: database session, current user and role checks."""

import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

import jwt
from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from examverse.db import get_session
from examverse.errors import Problem
from examverse.models import Role, User, UserStatus
from examverse.security import decode_access

Session = Annotated[AsyncSession, Depends(get_session)]


async def _user(session: Session, authorization: Annotated[str | None, Header()] = None) -> User | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    try:
        claims = decode_access(authorization[7:])
    except jwt.PyJWTError as e:
        raise Problem(401, "Invalid or expired token") from e
    user = await session.get(User, uuid.UUID(claims["sub"]))
    if user is None or user.status != UserStatus.ACTIVE:
        raise Problem(401, "Account is not active")
    return user


async def _required(user: Annotated[User | None, Depends(_user)]) -> User:
    if user is None:
        raise Problem(401, "Sign in required")
    return user


OptionalUser = Annotated[User | None, Depends(_user)]
CurrentUser = Annotated[User, Depends(_required)]


def require(*roles: Role) -> Callable[..., Coroutine[Any, Any, User]]:
    async def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise Problem(403, "Not allowed for your role")
        return user

    return check


Reviewer = Annotated[User, Depends(require(Role.REVIEWER, Role.ADMIN))]
Admin = Annotated[User, Depends(require(Role.ADMIN))]
