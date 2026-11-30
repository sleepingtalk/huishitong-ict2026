"""資料庫：SQLite（本機）／PostgreSQL（上線）共用。

本機預設：sqlite:///./data/app.db
上線設定環境變數 DATABASE_URL，例如：
    postgresql+psycopg://user:pass@host:5432/dbname
"""

import os
import pathlib

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, create_engine, event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from datetime import datetime

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}")

# Neon 給的是 postgresql://...；SQLAlchemy 預設會找 psycopg2，我們裝的是 psycopg 3
if DATABASE_URL.startswith("postgresql://") or DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.split("://", 1)[1]

# Neon 的連線字串預設帶 channel_binding=require，psycopg3 不一定支援，移除避免連不上
if "channel_binding=" in DATABASE_URL:
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    parts = urlsplit(DATABASE_URL)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
    DATABASE_URL = urlunsplit((parts.scheme, parts.netloc, parts.path,
                               urlencode(query), parts.fragment))

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
# Neon 的 pooler（pgbouncer transaction 模式）不支援 prepared statement
if "postgres" in DATABASE_URL and "-pooler." in DATABASE_URL:
    connect_args["prepare_threshold"] = None

engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=10000")
        cur.close()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"sqlite_autoincrement": True}  # 帳號 ID 不重用，避免舊資料撞主鍵

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    recovery_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WeightProfile(Base):
    __tablename__ = "weight_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    savings: Mapped[float] = mapped_column(Float, default=20)
    distance: Mapped[float] = mapped_column(Float, default=15)
    suitability: Mapped[float] = mapped_column(Float, default=20)
    taste: Mapped[float] = mapped_column(Float, default=15)
    quality: Mapped[float] = mapped_column(Float, default=10)
    personalization: Mapped[float] = mapped_column(Float, default=10)
    wait: Mapped[float] = mapped_column(Float, default=10)
    explore: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CouponUpload(Base):
    __tablename__ = "coupon_uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime: Mapped[str] = mapped_column(String(80), default="image/jpeg")
    image_data: Mapped[bytes] = mapped_column(LargeBinary)
    ocr_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Coupon(Base):
    __tablename__ = "coupons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("coupon_uploads.id"), nullable=True)
    title: Mapped[str | None] = mapped_column(String(140), nullable=True)  # 券面原名，例如「平台滿減券」
    platform: Mapped[str] = mapped_column(String(80), default="未知")
    shop: Mapped[str | None] = mapped_column(String(120), nullable=True)
    type: Mapped[str] = mapped_column(String(16), default="minus")  # minus | discount
    value: Mapped[float] = mapped_column(Float, default=0)
    min_spend: Mapped[float] = mapped_column(Float, default=0)
    period: Mapped[str] = mapped_column(String(16), default="all")
    weekdays: Mapped[str] = mapped_column(String(16), default="all")
    expiry: Mapped[str | None] = mapped_column(String(16), nullable=True)
    branches: Mapped[str | None] = mapped_column(String(120), nullable=True)
    stackable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    confidence: Mapped[str] = mapped_column(String(16), default="high")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Visit(Base):
    __tablename__ = "visits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    shop_name: Mapped[str] = mapped_column(String(120), index=True)
    visited_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    people: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spend: Mapped[float | None] = mapped_column(Float, nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("visits.id"), nullable=True)
    shop_name: Mapped[str] = mapped_column(String(120), index=True)
    rating: Mapped[int] = mapped_column(Integer, default=0)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WaitReport(Base):
    __tablename__ = "wait_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    shop_name: Mapped[str] = mapped_column(String(120), index=True)
    minutes: Mapped[int] = mapped_column(Integer, default=0)
    reported_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


def init_db():
    Base.metadata.create_all(engine)
    _ensure_columns()


def _ensure_columns():
    """舊資料庫補上新增欄位（SQLite 不支援自動遷移）。"""
    from sqlalchemy import inspect, text

    wanted = {
        "coupons": [("title", "VARCHAR(140)")],
    }
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, cols in wanted.items():
            if table not in existing_tables:
                continue
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols:
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
