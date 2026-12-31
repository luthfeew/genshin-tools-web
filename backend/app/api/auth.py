from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, field_validator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import api_error, enforce_rate_limit, get_current_user, serialize_user
from app.core.config import settings
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    needs_rehash,
    session_expiry,
    utcnow_naive,
    verify_password,
)
from app.db.models import User, UserSession
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterPayload(BaseModel):
    email: str
    password: str
    display_name: str = ""

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip().lower()
        if not _EMAIL_RE.match(value) or len(value) > 320:
            raise ValueError("Format email tidak valid.")
        return value


class LoginPayload(BaseModel):
    email: str
    password: str


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )


async def _create_session(db: AsyncSession, user: User, request: Request) -> str:
    token = generate_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_session_token(token),
            expires_at=session_expiry(settings.session_ttl_days),
            user_agent=(request.headers.get("user-agent") or "")[:250],
        )
    )
    await db.commit()
    return token


@router.post("/register", status_code=201)
async def register(
    payload: RegisterPayload, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> dict:
    await enforce_rate_limit(request, "register", limit=30, ttl=600)
    email = payload.email.strip().lower()
    if len(payload.password) < 8 or len(payload.password) > 128:
        raise api_error(400, "weak_password", "Password harus 8–128 karakter.")
    display_name = payload.display_name.strip()[:60] or email.split("@", 1)[0][:60]

    existing = await db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise api_error(409, "email_taken", "Email sudah terdaftar. Silakan login.")

    user = User(email=email, password_hash=hash_password(payload.password), display_name=display_name)
    db.add(user)
    await db.flush()
    token = await _create_session(db, user, request)
    _set_session_cookie(response, token)
    return await serialize_user(db, user)


@router.post("/login")
async def login(
    payload: LoginPayload, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> dict:
    await enforce_rate_limit(request, "login", limit=40, ttl=600)
    email = payload.email.strip().lower()
    user = await db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise api_error(401, "invalid_credentials", "Email atau password salah.")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    token = await _create_session(db, user, request)
    _set_session_cookie(response, token)
    return await serialize_user(db, user)


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> Response:
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        await db.execute(delete(UserSession).where(UserSession.token_hash == hash_session_token(token)))
        await db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
    return Response(status_code=204)


@router.get("/me")
async def me(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    return await serialize_user(db, user)


@router.get("/sessions")
async def sessions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    rows = (
        await db.scalars(
            select(UserSession)
            .where(UserSession.user_id == user.id, UserSession.expires_at > utcnow_naive())
            .order_by(UserSession.created_at.desc())
        )
    ).all()
    return [
        {"id": s.id, "created_at": s.created_at.isoformat(), "expires_at": s.expires_at.isoformat()}
        for s in rows
    ]
