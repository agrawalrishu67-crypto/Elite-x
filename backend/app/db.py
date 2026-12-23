from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy import JSON, BigInteger, DateTime, Float, ForeignKey, Index, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import settings


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(10), default="member")  # owner | member
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CandleRow(Base):
    """XAUUSD only. ts is the candle's open time in unix seconds, UTC. Only closed candles are stored."""

    __tablename__ = "candles"
    tf: Mapped[str] = mapped_column(String(4), primary_key=True)
    ts: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    o: Mapped[float] = mapped_column(Float)
    h: Mapped[float] = mapped_column(Float)
    l: Mapped[float] = mapped_column(Float)
    c: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(20))


class Sync(Base):
    __tablename__ = "sync_state"
    tf: Mapped[str] = mapped_column(String(4), primary_key=True)
    fetched_at: Mapped[int] = mapped_column(BigInteger, default=0)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    forming: Mapped[dict | None] = mapped_column(JSON, default=None)


class Usage(Base):
    """Daily counters, so provider and AI limits survive a restart."""

    __tablename__ = "usage"
    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class EventRow(Base):
    """A scheduled release, as its publisher announced it. Never written by a model."""

    __tablename__ = "events"
    ts: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), primary_key=True)
    source: Mapped[str] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(String(300))
    importance: Mapped[str] = mapped_column(String(6))
    fetched_at: Mapped[int] = mapped_column(BigInteger, default=0)


class Analysis(Base):
    __tablename__ = "analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    tf: Mapped[str] = mapped_column(String(4))
    data_ts: Mapped[int] = mapped_column(BigInteger)
    report: Mapped[dict] = mapped_column(JSON)
    explanation: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (Index("ix_analyses_user_created", "user_id", "created_at"),)


class RiskLimits(Base):
    """One row per user: the limits they set for themselves."""

    __tablename__ = "risk_limits"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Verdict(Base):
    """A finished two-model judgement, kept with the exact report it was made from."""

    __tablename__ = "verdicts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    tf: Mapped[str] = mapped_column(String(4))
    data_ts: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(4))
    report: Mapped[dict] = mapped_column(JSON)
    consensus: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (Index("ix_verdicts_user_created", "user_id", "created_at"),)


class Annotation(Base):
    __tablename__ = "annotations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    tf: Mapped[str] = mapped_column(String(4))
    kind: Mapped[str] = mapped_column(String(10))  # line | box | note
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Trade(Base):
    __tablename__ = "trades"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ticket: Mapped[str] = mapped_column(String(40))
    direction: Mapped[int] = mapped_column(Integer)
    lots: Mapped[float] = mapped_column(Float)
    open_ts: Mapped[int] = mapped_column(BigInteger)
    close_ts: Mapped[int] = mapped_column(BigInteger)
    open_price: Mapped[float] = mapped_column(Float)
    close_price: Mapped[float] = mapped_column(Float)
    sl: Mapped[float | None] = mapped_column(Float, default=None)
    tp: Mapped[float | None] = mapped_column(Float, default=None)
    net: Mapped[float] = mapped_column(Float)  # profit + commission + swap, account currency
    note: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (Index("uq_trades_user_ticket", "user_id", "ticket", unique=True),)


@lru_cache
def factory() -> sessionmaker[Session]:
    return sessionmaker(create_engine(settings().database_url, pool_pre_ping=True), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with factory()() as s:
        yield s
