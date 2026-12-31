from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.security import utcnow_naive


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)

    connections: Mapped[list["Connection"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Connection(Base):
    """A linked HoYoLAB account belonging to a site user.

    Sensitive material (cookies/authkey) is never stored in plaintext.
    - storage_mode == "persistent": ``cookies_enc`` lives in this row (encrypted).
    - storage_mode == "session": credentials live in the TTL cache only and
      ``cookies_enc`` stays NULL; the connection becomes unusable after logout/TTL.
    """

    __tablename__ = "connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(80), default="")
    hoyolab_uid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    region: Mapped[str] = mapped_column(String(16), default="os")
    storage_mode: Mapped[str] = mapped_column(String(16), default="session")
    cookie_status: Mapped[str] = mapped_column(String(24), default="unverified")
    cookies_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_version: Mapped[int] = mapped_column(Integer, default=1)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow_naive, onupdate=utcnow_naive
    )

    user: Mapped["User"] = relationship(back_populates="connections")
    game_accounts: Mapped[list["GameAccount"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )
    checkin_settings: Mapped[list["CheckinSetting"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )
    authkeys: Mapped[list["Authkey"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )


class Authkey(Base):
    """Per-game wish/warp authkeys (persistent storage mode only)."""

    __tablename__ = "authkeys"
    __table_args__ = (UniqueConstraint("connection_id", "game", name="uq_authkey_game"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("connections.id", ondelete="CASCADE"), index=True
    )
    game: Mapped[str] = mapped_column(String(24))
    uid: Mapped[str] = mapped_column(String(32))
    key_enc: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)

    connection: Mapped["Connection"] = relationship(back_populates="authkeys")


class GameAccount(Base):
    __tablename__ = "game_accounts"
    __table_args__ = (UniqueConstraint("connection_id", "game", "uid", name="uq_game_account"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("connections.id", ondelete="CASCADE"), index=True
    )
    game: Mapped[str] = mapped_column(String(24))
    uid: Mapped[str] = mapped_column(String(32))
    nickname: Mapped[str | None] = mapped_column(String(80), nullable=True)
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    server: Mapped[str | None] = mapped_column(String(32), nullable=True)
    selected: Mapped[bool] = mapped_column(Boolean, default=False)

    connection: Mapped["Connection"] = relationship(back_populates="game_accounts")


class CheckinSetting(Base):
    __tablename__ = "checkin_settings"
    __table_args__ = (UniqueConstraint("connection_id", "game", name="uq_checkin_game"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("connections.id", ondelete="CASCADE"), index=True
    )
    game: Mapped[str] = mapped_column(String(24))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_message: Mapped[str | None] = mapped_column(String(255), nullable=True)

    connection: Mapped["Connection"] = relationship(back_populates="checkin_settings")


class DailyClaimLog(Base):
    __tablename__ = "daily_claim_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("connections.id", ondelete="CASCADE"), index=True
    )
    game: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(String(255), default="")
    reward_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reward_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    claimed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)


class WishImport(Base):
    __tablename__ = "wish_imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("connections.id", ondelete="CASCADE"), index=True
    )
    game: Mapped[str] = mapped_column(String(24), default="genshin")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    total_fetched: Mapped[int] = mapped_column(Integer, default=0)
    cursor_end_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Wish(Base):
    __tablename__ = "wishes"
    __table_args__ = (
        UniqueConstraint("user_id", "game", "uid", "wish_id", name="uq_wish"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("connections.id", ondelete="CASCADE"), index=True
    )
    game: Mapped[str] = mapped_column(String(24))
    uid: Mapped[str] = mapped_column(String(32))
    wish_id: Mapped[str] = mapped_column(String(32))
    banner_type: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(120))
    item_type: Mapped[str] = mapped_column(String(24), default="")
    rarity: Mapped[int] = mapped_column(Integer, default=0)
    time: Mapped[datetime] = mapped_column(DateTime)


class ServiceCredential(Base):
    """Site-wide service credentials (e.g. cookie used for public UID search).

    These are managed by the site admin, not tied to a single user's connections,
    and are only ever used for explicitly allowed (public, read-only) features.
    """

    __tablename__ = "service_credentials"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    cookie_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(24), default="unverified")
    hoyolab_uid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow_naive, onupdate=utcnow_naive
    )


class ShareLink(Base):
    __tablename__ = "share_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[int | None] = mapped_column(
        ForeignKey("connections.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(24), default="wishes")
    game: Mapped[str] = mapped_column(String(24), default="genshin")
    include_uid: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive)
