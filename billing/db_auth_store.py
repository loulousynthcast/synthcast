"""
billing/db_auth_store.py
PostgreSQL-backed auth store for Synthcast.
Replaces the in-memory _users dict in auth_routes.py.
Accounts survive Railway redeploys.
"""

import os
import uuid
import time
from typing import Optional
from sqlalchemy import create_engine, Column, String, Float, Boolean, Text, Integer
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///synthcast_auth.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class AuthUser(Base):
    __tablename__ = "auth_users"
    creator_id          = Column(String, primary_key=True)
    email               = Column(String, unique=True, nullable=False, index=True)
    name                = Column(String, nullable=False)
    password_hash       = Column(String, nullable=False)
    tier                = Column(String, default="free")
    created_at          = Column(Float, default=time.time)
    google_id           = Column(String, nullable=True)
    bio                 = Column(Text, nullable=True)
    creator_handle      = Column(String, nullable=True)
    avatar_name         = Column(String, nullable=True)
    photo_url           = Column(String, nullable=True)
    elevenlabs_api_key  = Column(String, nullable=True)
    elevenlabs_voice_id = Column(String, nullable=True)
    openai_api_key      = Column(String, nullable=True)
    heygen_api_key      = Column(String, nullable=True)
    heygen_avatar_id    = Column(String, nullable=True)
    youtube_api_key     = Column(String, nullable=True)
    youtube_video_id    = Column(String, nullable=True)
    youtube_channel_id  = Column(String, nullable=True)
    # Creator Knowledge Base
    creator_bio         = Column(Text, nullable=True)
    creator_niche       = Column(String, nullable=True)
    creator_faq         = Column(Text, nullable=True)
    signature_phrases   = Column(Text, nullable=True)
    banned_words        = Column(Text, nullable=True)
    speaking_style      = Column(Text, nullable=True)
    twitch_channel      = Column(String, nullable=True)
    twitch_token        = Column(String, nullable=True)
    tiktok_handle       = Column(String, nullable=True)
    overlay_key         = Column(String, nullable=True, index=True)


class UsageCounter(Base):
    """Monthly AI response counter per creator (for plan limits)."""
    __tablename__ = "usage_counters"
    creator_id = Column(String, primary_key=True)
    month      = Column(String, primary_key=True)   # e.g. "2026-12"
    responses  = Column(Integer, default=0)
    analyses   = Column(Integer, default=0)


Base.metadata.create_all(bind=engine)

# Migration — add platform columns if missing
try:
    from sqlalchemy import text as sql_text
    with engine.connect() as conn:
        for col in [
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS youtube_api_key VARCHAR",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS youtube_video_id VARCHAR",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS twitch_channel VARCHAR",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS twitch_token VARCHAR",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS tiktok_handle VARCHAR",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS youtube_channel_id VARCHAR",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS creator_bio TEXT",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS creator_niche VARCHAR",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS creator_faq TEXT",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS signature_phrases TEXT",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS banned_words TEXT",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS speaking_style TEXT",
            "ALTER TABLE auth_users ADD COLUMN IF NOT EXISTS overlay_key VARCHAR",
        ]:
            try:
                conn.execute(sql_text(col))
                conn.commit()
            except:
                pass
except Exception as e:
    print(f"[AuthDB] Migration note: {e}")

print("[AuthDB] PostgreSQL auth store initialized")


def _row_to_dict(user: AuthUser) -> dict:
    return {
        "creator_id":          user.creator_id,
        "email":               user.email,
        "name":                user.name,
        "password_hash":       user.password_hash,
        "tier":                user.tier,
        "created_at":          user.created_at,
        "google_id":           user.google_id,
        "bio":                 user.bio,
        "creator_handle":      user.creator_handle,
        "avatar_name":         user.avatar_name,
        "photo_url":           user.photo_url,
        "elevenlabs_api_key":  user.elevenlabs_api_key,
        "elevenlabs_voice_id": user.elevenlabs_voice_id,
        "openai_api_key":      user.openai_api_key,
        "heygen_api_key":      user.heygen_api_key,
        "heygen_avatar_id":    user.heygen_avatar_id,
        "youtube_api_key":     user.youtube_api_key,
        "youtube_video_id":    user.youtube_video_id,
        "youtube_channel_id":  user.youtube_channel_id,
        "creator_bio":         user.creator_bio,
        "creator_niche":       user.creator_niche,
        "creator_faq":         user.creator_faq,
        "signature_phrases":   user.signature_phrases,
        "banned_words":        user.banned_words,
        "speaking_style":      user.speaking_style,
        "twitch_channel":      user.twitch_channel,
        "twitch_token":        user.twitch_token,
        "tiktok_handle":       user.tiktok_handle,
        "overlay_key":         user.overlay_key,
    }


def get_user_by_email(email: str) -> Optional[dict]:
    with SessionLocal() as db:
        user = db.query(AuthUser).filter(AuthUser.email == email.lower()).first()
        return _row_to_dict(user) if user else None


def get_user_by_id(creator_id: str) -> Optional[dict]:
    with SessionLocal() as db:
        user = db.query(AuthUser).filter(AuthUser.creator_id == creator_id).first()
        return _row_to_dict(user) if user else None


def create_user(email: str, name: str, password_hash: str, tier: str = "free",
                google_id: str = None, creator_id: str = None) -> dict:
    if not creator_id:
        creator_id = email.split("@")[0].lower().replace(".", "_") + "_" + str(uuid.uuid4())[:6]

    with SessionLocal() as db:
        existing = db.query(AuthUser).filter(AuthUser.email == email.lower()).first()
        if existing:
            return _row_to_dict(existing)

        user = AuthUser(
            creator_id=creator_id,
            email=email.lower(),
            name=name,
            password_hash=password_hash,
            tier=tier,
            created_at=time.time(),
            google_id=google_id,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        print(f"[AuthDB] Created user: {email}")
        return _row_to_dict(user)


def update_user(creator_id: str, **kwargs) -> Optional[dict]:
    with SessionLocal() as db:
        user = db.query(AuthUser).filter(AuthUser.creator_id == creator_id).first()
        if not user:
            return None
        for key, value in kwargs.items():
            if hasattr(user, key):
                setattr(user, key, value)
        db.commit()
        db.refresh(user)
        return _row_to_dict(user)


def list_all_users() -> list:
    with SessionLocal() as db:
        users = db.query(AuthUser).all()
        return [_row_to_dict(u) for u in users]


# ── OVERLAY KEY (OBS Browser Source) ─────────────────────────────────────────

def get_user_by_overlay_key(overlay_key: str) -> Optional[dict]:
    if not overlay_key or len(overlay_key) < 16:
        return None
    with SessionLocal() as db:
        user = db.query(AuthUser).filter(AuthUser.overlay_key == overlay_key).first()
        return _row_to_dict(user) if user else None


def ensure_overlay_key(creator_id: str, regenerate: bool = False) -> Optional[str]:
    """Return the creator's overlay key, creating (or rotating) it if needed."""
    import secrets
    with SessionLocal() as db:
        user = db.query(AuthUser).filter(AuthUser.creator_id == creator_id).first()
        if not user:
            return None
        if regenerate or not user.overlay_key:
            user.overlay_key = secrets.token_urlsafe(24)
            db.commit()
            db.refresh(user)
        return user.overlay_key


# ── USAGE COUNTERS (plan limits) ─────────────────────────────────────────────

def _month_key() -> str:
    return time.strftime("%Y-%m", time.gmtime())


def get_usage(creator_id: str) -> dict:
    with SessionLocal() as db:
        row = db.query(UsageCounter).filter(
            UsageCounter.creator_id == creator_id,
            UsageCounter.month == _month_key()).first()
        return {"responses": (row.responses or 0) if row else 0,
                "analyses": (row.analyses or 0) if row else 0}


def increment_usage(creator_id: str, field: str = "responses") -> int:
    """Atomically-ish bump a monthly counter and return the new value."""
    if field not in ("responses", "analyses"):
        return 0
    with SessionLocal() as db:
        row = db.query(UsageCounter).filter(
            UsageCounter.creator_id == creator_id,
            UsageCounter.month == _month_key()).first()
        if not row:
            row = UsageCounter(creator_id=creator_id, month=_month_key(), responses=0, analyses=0)
            db.add(row)
        setattr(row, field, (getattr(row, field) or 0) + 1)
        db.commit()
        return getattr(row, field)
