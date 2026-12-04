"""
synthcast/api/main.py

FastAPI server for the Synthcast agent engine.
Exposes the response engine, session management,
viewer memory, and stream control as HTTP endpoints.

Run with:
    uvicorn api.main:app --reload --port 8000

Docs available at:
    http://localhost:8000/docs
"""

import os
import time
import asyncio
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse
from pydantic import BaseModel, Field

from dotenv import load_dotenv

load_dotenv()

# ── Import agent modules ───────────────────────────────────────────────────────
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent.response_engine import (
    ResponseEngine, BrandKit, IncomingComment,
    CommentType, Priority
)
from agent.llm_clients import get_llm_client
from agent.memory import get_memory_store
from agent.queue import CommentQueue
from billing.routes import router as billing_router
from database import init_db


# ── APP STATE ─────────────────────────────────────────────────────────────────

class AppState:
    """Singleton holding live session state."""
    engine: Optional[ResponseEngine] = None
    queue: Optional[CommentQueue] = None
    session_start: Optional[float] = None
    session_id: Optional[str] = None
    brand_kit: Optional[BrandKit] = None
    comments_processed: int = 0
    responses_spoken: int = 0
    is_live: bool = False

state = AppState()


# ── LIFESPAN ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    print("Synthcast API starting...")
    init_db()
    yield
    print("Synthcast API shutting down.")

app = FastAPI(
    title="Synthcast API",
    description="AI avatar agent engine for live stream interaction.",
    version="0.1.0",
    lifespan=lifespan,
)

# ── CORS (allow frontend + stream listener to call this) ──────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # tighten to your domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── BILLING ROUTES
app.include_router(billing_router)
from billing.auth_routes import router as auth_router
app.include_router(auth_router)
from billing.google_auth import router as google_auth_router
app.include_router(google_auth_router)
from api.creole_routes import router as creole_router
app.include_router(creole_router)
from api.waitlist_routes import router as waitlist_router
app.include_router(waitlist_router)
from billing.password_reset import router as password_reset_router
app.include_router(password_reset_router)
from billing.stripe_checkout import router as stripe_checkout_router
app.include_router(stripe_checkout_router)
from api.stream_routes import router as stream_router
app.include_router(stream_router)
from api.analytics_routes import router as analytics_router
app.include_router(analytics_router)
from api.websocket_routes import router as ws_router
app.include_router(ws_router)

# ── REQUEST / RESPONSE MODELS ─────────────────────────────────────────────────

class BrandKitRequest(BaseModel):
    creator_name: str = Field(..., example="Alex Johnson")
    avatar_name: str = Field(..., example="AI Alex")
    personality: str = Field(..., example="confident, warm, direct, never sarcastic")
    tone_adjectives: list[str] = Field(default=["warm", "direct"])
    banned_topics: list[str] = Field(default=["politics", "religion"])
    banned_words: list[str] = Field(default=[])
    approved_topics: list[str] = Field(default=[])
    cta_scripts: list[str] = Field(default=["Follow for more!"])
    language: str = Field(default="en")
    humor_level: int = Field(default=5, ge=1, le=10)
    formality: int = Field(default=5, ge=1, le=10)
    max_response_words: int = Field(default=40, ge=10, le=100)


class StartSessionRequest(BaseModel):
    brand_kit: BrandKitRequest
    llm_provider: str = Field(default="openai", example="openai")
    memory_backend: str = Field(default="memory", example="memory")
    min_priority: int = Field(default=3, ge=0, le=10,
        description="Minimum priority to respond to (0=all, 3=low+, 7=high+)")


class CommentRequest(BaseModel):
    platform: str = Field(..., example="tiktok")
    username: str = Field(..., example="superfan99")
    text: str = Field(..., example="What camera do you use?")
    gift_value: float = Field(default=0.0, ge=0)
    is_new_follower: bool = Field(default=False)
    is_subscriber: bool = Field(default=False)


class AgentResponseOut(BaseModel):
    text: str
    tone: str
    should_speak: bool
    estimated_duration_s: float
    priority: int
    metadata: dict


class SessionStatus(BaseModel):
    is_live: bool
    session_id: Optional[str]
    session_duration_s: Optional[float]
    comments_processed: int
    responses_spoken: int
    queue_size: int
    memory_stats: Optional[dict]




# ── LEGAL PAGES ──────────────────────────────────────────────────────────────

@app.get("/privacy", response_class=HTMLResponse, tags=["legal"])
async def privacy_policy():
    return """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Synthcast Privacy Policy</title>
<style>body{font-family:system-ui,sans-serif;max-width:800px;margin:40px auto;padding:0 20px;color:#1a1a1a;line-height:1.7}h1{font-size:2em;margin-bottom:8px}h2{margin-top:32px;font-size:1.2em}p,li{color:#333}a{color:#5B4FD4}.header{background:#07070A;color:white;padding:20px;border-radius:8px;margin-bottom:32px}.logo{font-size:1.4em;font-weight:700;letter-spacing:.05em}</style>
</head><body>
<div class="header"><div class="logo">SYNTHCAST</div><div style="font-size:.85em;opacity:.7;margin-top:4px">Privacy Policy</div></div>
<h1>Privacy Policy</h1>
<p><strong>Last updated: May 2026</strong></p>
<p>Synthcast ("we", "us", or "our") operates the Synthcast platform, an AI-powered live streaming service. This Privacy Policy explains how we collect, use, and protect your information.</p>
<h2>1. Information We Collect</h2>
<ul>
<li><strong>Account information:</strong> Name, email address, and username when you register.</li>
<li><strong>Stream data:</strong> Comments, usernames, and interactions from your live streams for the purpose of generating AI responses.</li>
<li><strong>API keys:</strong> Third-party API keys you provide (ElevenLabs, HeyGen, OpenAI) are stored encrypted and used solely to power your avatar.</li>
<li><strong>Usage data:</strong> Session duration, comment counts, and engagement metrics.</li>
</ul>
<h2>2. How We Use Your Information</h2>
<ul>
<li>To operate and improve the Synthcast platform.</li>
<li>To generate AI responses to your live stream viewers.</li>
<li>To process payments via Stripe.</li>
<li>To send service-related communications.</li>
</ul>
<h2>3. TikTok Data</h2>
<p>When you connect your TikTok account, Synthcast accesses live stream comment data via the TikTok Live API. This data is used in real time to generate responses and is not stored beyond your active session. We do not sell or share TikTok user data with third parties.</p>
<h2>4. Data Sharing</h2>
<p>We do not sell your personal data. We share data only with service providers necessary to operate Synthcast (Stripe for payments, Railway for hosting, OpenAI for AI responses).</p>
<h2>5. Data Security</h2>
<p>We implement industry-standard security measures to protect your data. API keys are stored encrypted. We use HTTPS for all communications.</p>
<h2>6. Your Rights</h2>
<p>You may request deletion of your account and associated data at any time by contacting us at privacy@synthcast.io.</p>
<h2>7. Contact</h2>
<p>For privacy questions: <a href="mailto:privacy@synthcast.io">privacy@synthcast.io</a></p>
</body></html>"""


@app.get("/terms", response_class=HTMLResponse, tags=["legal"])
async def terms_of_service():
    return """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Synthcast Terms of Service</title>
<style>body{font-family:system-ui,sans-serif;max-width:800px;margin:40px auto;padding:0 20px;color:#1a1a1a;line-height:1.7}h1{font-size:2em;margin-bottom:8px}h2{margin-top:32px;font-size:1.2em}p,li{color:#333}a{color:#5B4FD4}.header{background:#07070A;color:white;padding:20px;border-radius:8px;margin-bottom:32px}.logo{font-size:1.4em;font-weight:700;letter-spacing:.05em}</style>
</head><body>
<div class="header"><div class="logo">SYNTHCAST</div><div style="font-size:.85em;opacity:.7;margin-top:4px">Terms of Service</div></div>
<h1>Terms of Service</h1>
<p><strong>Last updated: May 2026</strong></p>
<p>By using Synthcast, you agree to these Terms of Service. Please read them carefully.</p>
<h2>1. Service Description</h2>
<p>Synthcast is an AI-powered live streaming platform that enables creators to deploy AI avatars that interact with their audience in real time. The service includes voice cloning, video avatar generation, and multi-platform streaming capabilities.</p>
<h2>2. Eligibility</h2>
<p>You must be at least 18 years old to use Synthcast. By using the service, you confirm you meet this requirement.</p>
<h2>3. Acceptable Use</h2>
<p>You agree not to use Synthcast to:</p>
<ul>
<li>Violate any applicable laws or regulations.</li>
<li>Impersonate others without consent.</li>
<li>Generate harmful, abusive, or illegal content.</li>
<li>Violate TikTok, Twitch, YouTube, or Instagram terms of service.</li>
<li>Attempt to reverse engineer or circumvent platform security.</li>
</ul>
<h2>4. Subscriptions and Billing</h2>
<p>Synthcast offers Free, Creator ($29/mo), and Pro ($79/mo) plans. Subscriptions are billed monthly via Stripe. You may cancel at any time. Refunds are handled on a case-by-case basis.</p>
<h2>5. AI-Generated Content</h2>
<p>You are responsible for all content generated by your AI avatar. Synthcast provides the technology but does not control or moderate AI-generated responses in real time.</p>
<h2>6. API Keys and Third-Party Services</h2>
<p>Free and Creator tier users provide their own API keys. You are responsible for compliance with the terms of those third-party services (ElevenLabs, HeyGen, OpenAI).</p>
<h2>7. Termination</h2>
<p>We reserve the right to suspend or terminate accounts that violate these terms.</p>
<h2>8. Limitation of Liability</h2>
<p>Synthcast is provided "as is" without warranty. We are not liable for damages arising from use of the service.</p>
<h2>9. Contact</h2>
<p>For legal questions: <a href="mailto:legal@synthcast.io">legal@synthcast.io</a></p>
</body></html>"""


# ── HEALTH ────────────────────────────────────────────────────────────────────

@app.get("/health", tags=["system"])
async def health():
    return {
        "status": "ok",
        "version": "0.1.0",
        "is_live": state.is_live,
        "timestamp": time.time(),
    }


# ── SESSION MANAGEMENT ────────────────────────────────────────────────────────

@app.post("/session/start", tags=["session"])
async def start_session(req: StartSessionRequest):
    """
    Initialize a live stream session.
    Call this before going live. Sets up the engine, brand kit, and queue.
    """
    if state.is_live:
        raise HTTPException(400, "Session already active. Call /session/stop first.")

    # Build brand kit
    kit = BrandKit(
        creator_name=req.brand_kit.creator_name,
        avatar_name=req.brand_kit.avatar_name,
        personality=req.brand_kit.personality,
        tone_adjectives=req.brand_kit.tone_adjectives,
        banned_topics=req.brand_kit.banned_topics,
        banned_words=req.brand_kit.banned_words,
        approved_topics=req.brand_kit.approved_topics,
        cta_scripts=req.brand_kit.cta_scripts,
        language=req.brand_kit.language,
        humor_level=req.brand_kit.humor_level,
        formality=req.brand_kit.formality,
        max_response_words=req.brand_kit.max_response_words,
    )

    # Build engine
    llm_client = get_llm_client(req.llm_provider)
    memory_store = get_memory_store(req.memory_backend)

    min_priority = Priority(req.min_priority) if req.min_priority in [p.value for p in Priority] else Priority.LOW

    state.engine = ResponseEngine(
        brand_kit=kit,
        llm_client=llm_client,
        memory_store=memory_store,
        min_priority=min_priority,
    )
    state.queue = CommentQueue(max_size=500)
    state.brand_kit = kit
    state.session_start = time.time()
    state.session_id = f"session_{int(state.session_start)}"
    state.comments_processed = 0
    state.responses_spoken = 0
    state.is_live = True

    return {
        "session_id": state.session_id,
        "status": "live",
        "creator": kit.creator_name,
        "avatar": kit.avatar_name,
        "llm_provider": req.llm_provider,
        "started_at": state.session_start,
    }


@app.post("/session/stop", tags=["session"])
async def stop_session():
    """End the current live session and return final stats."""
    if not state.is_live:
        raise HTTPException(400, "No active session.")

    duration = time.time() - state.session_start if state.session_start else 0
    mem_stats = state.engine.memory.get_stats() if state.engine and state.engine.memory else {}
    queue_stats = state.queue.stats() if state.queue else {}

    final = {
        "session_id": state.session_id,
        "duration_s": round(duration, 1),
        "duration_min": round(duration / 60, 1),
        "comments_processed": state.comments_processed,
        "responses_spoken": state.responses_spoken,
        "memory": mem_stats,
        "queue": queue_stats,
    }

    # Reset state
    state.engine = None
    state.queue = None
    state.session_start = None
    state.session_id = None
    state.is_live = False

    return final


@app.get("/session/status", response_model=SessionStatus, tags=["session"])
async def session_status():
    """Get current session stats. Poll this from the dashboard."""
    duration = time.time() - state.session_start if state.session_start else None
    mem_stats = state.engine.memory.get_stats() if state.engine and state.engine.memory else None
    queue_size = state.queue.size() if state.queue else 0

    return SessionStatus(
        is_live=state.is_live,
        session_id=state.session_id,
        session_duration_s=round(duration, 1) if duration else None,
        comments_processed=state.comments_processed,
        responses_spoken=state.responses_spoken,
        queue_size=queue_size,
        memory_stats=mem_stats,
    )


# ── CORE COMMENT PROCESSING ───────────────────────────────────────────────────

def _require_session():
    """Dependency: raises 400 if no active session."""
    if not state.is_live or not state.engine:
        raise HTTPException(400, "No active session. Call /session/start first.")
    return state.engine


@app.post("/comment/process", response_model=Optional[AgentResponseOut], tags=["agent"])
async def process_comment(
    req: CommentRequest,
    engine: ResponseEngine = Depends(_require_session),
):
    """
    Process a single live comment synchronously.
    Returns the agent response, or null if the comment was skipped
    (spam, toxic, low priority, banned topic).

    This is the primary endpoint called by the stream listener.
    """
    comment = IncomingComment(
        platform=req.platform,
        username=req.username,
        text=req.text,
        gift_value=req.gift_value,
        is_new_follower=req.is_new_follower,
        is_subscriber=req.is_subscriber,
    )

    # Run in thread pool to avoid blocking the event loop during LLM call
    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(None, engine.process, comment)

    state.comments_processed += 1

    if response is None:
        return None

    state.responses_spoken += 1
    return AgentResponseOut(**response.to_dict())


@app.post("/comment/batch", tags=["agent"])
async def process_batch(
    comments: list[CommentRequest],
    engine: ResponseEngine = Depends(_require_session),
):
    """
    Process multiple comments in sequence.
    Useful for replaying a backlog when the stream resumes.
    Returns list of responses (None entries = skipped comments).
    """
    results = []
    loop = asyncio.get_event_loop()

    for req in comments[:20]:  # cap at 20 per batch
        comment = IncomingComment(
            platform=req.platform,
            username=req.username,
            text=req.text,
            gift_value=req.gift_value,
            is_new_follower=req.is_new_follower,
            is_subscriber=req.is_subscriber,
        )
        response = await loop.run_in_executor(None, engine.process, comment)
        state.comments_processed += 1

        if response:
            state.responses_spoken += 1
            results.append(response.to_dict())
        else:
            results.append(None)

    return {"processed": len(results), "responses": results}


# ── BRAND KIT ─────────────────────────────────────────────────────────────────

@app.get("/brand-kit", tags=["config"])
async def get_brand_kit():
    """Return the active brand kit configuration."""
    if not state.brand_kit:
        raise HTTPException(400, "No active session.")
    kit = state.brand_kit
    return {
        "creator_name": kit.creator_name,
        "avatar_name": kit.avatar_name,
        "personality": kit.personality,
        "banned_topics": kit.banned_topics,
        "banned_words": kit.banned_words,
        "humor_level": kit.humor_level,
        "formality": kit.formality,
        "max_response_words": kit.max_response_words,
        "language": kit.language,
    }


@app.patch("/brand-kit/banned-topics", tags=["config"])
async def update_banned_topics(topics: list[str]):
    """Hot-update banned topics mid-stream without restarting the session."""
    if not state.engine:
        raise HTTPException(400, "No active session.")
    state.engine.brand_kit.banned_topics = topics
    state.brand_kit.banned_topics = topics
    return {"banned_topics": topics}


@app.patch("/brand-kit/cta", tags=["config"])
async def update_cta(scripts: list[str]):
    """Hot-swap CTA scripts mid-stream."""
    if not state.engine:
        raise HTTPException(400, "No active session.")
    state.engine.brand_kit.cta_scripts = scripts
    state.brand_kit.cta_scripts = scripts
    return {"cta_scripts": scripts}


# ── VIEWER MEMORY ─────────────────────────────────────────────────────────────

@app.get("/memory/viewer/{platform}/{username}", tags=["memory"])
async def get_viewer(platform: str, username: str):
    """Look up a specific viewer's profile."""
    if not state.engine or not state.engine.memory:
        raise HTTPException(400, "No active session or memory store.")
    viewer = state.engine.memory.get_viewer(platform, username)
    if not viewer:
        raise HTTPException(404, f"No memory for {username} on {platform}.")
    from dataclasses import asdict
    return asdict(viewer)


@app.get("/memory/stats", tags=["memory"])
async def memory_stats():
    """Aggregated audience stats for the dashboard."""
    if not state.engine or not state.engine.memory:
        raise HTTPException(400, "No active session.")
    return state.engine.memory.get_stats()


@app.post("/memory/viewer/{platform}/{username}/fact", tags=["memory"])
async def add_viewer_fact(platform: str, username: str, fact: str):
    """
    Manually tag a viewer with a notable fact.
    e.g. POST /memory/viewer/tiktok/superfan99/fact?fact=loves+cooking
    The agent will reference this in future responses to that viewer.
    """
    if not state.engine or not state.engine.memory:
        raise HTTPException(400, "No active session.")
    state.engine.memory.add_fact(platform, username, fact)
    return {"username": username, "fact": fact, "status": "added"}


# ── QUEUE ─────────────────────────────────────────────────────────────────────

@app.get("/queue/stats", tags=["queue"])
async def queue_stats():
    """Current queue depth and throughput metrics."""
    if not state.queue:
        raise HTTPException(400, "No active session.")
    return state.queue.stats()


@app.delete("/queue/clear", tags=["queue"])
async def clear_queue():
    """
    Drain the comment queue.
    Use when the stream is overwhelmed — drops all queued comments
    and starts fresh. Gifts already processed are unaffected.
    """
    if not state.queue:
        raise HTTPException(400, "No active session.")
    size_before = state.queue.size()
    state.queue.clear()
    return {"cleared": size_before, "queue_size": 0}




# ── CREATOR PROFILES ──────────────────────────────────────────────────────────

@app.get("/creator/profile/{username}", tags=["creators"])
async def get_creator_profile(username: str):
    """Get public creator profile by username/handle."""
    from billing.db_auth_store import get_user_by_email, list_all_users

    # Search by handle, email prefix, or creator_id
    user = None
    all_users = list_all_users()
    for u in all_users:
        handle = (u.get("creator_handle") or "").lstrip("@").lower()
        email_prefix = u.get("email", "").split("@")[0].lower()
        creator_id = u.get("creator_id", "").lower()

        if (handle == username.lower() or
            email_prefix == username.lower() or
            creator_id.startswith(username.lower())):
            user = u
            break

    if not user:
        raise HTTPException(404, "Creator not found.")

    creator_id = user["creator_id"]

    # Get analytics summary
    total_sessions = 0
    total_comments = 0
    total_viewers = 0
    platforms = ["TikTok", "Twitch", "YouTube"]

    try:
        from api.analytics_routes import SessionLocal, StreamSession
        from sqlalchemy import func
        with SessionLocal() as db:
            sessions = db.query(StreamSession).filter(
                StreamSession.creator_id == creator_id
            ).all()
            total_sessions = len(sessions)
            total_comments = sum(s.comments_processed for s in sessions)
            total_viewers = sum(s.unique_viewers for s in sessions)
    except Exception as e:
        print(f"[Profile] Analytics error: {e}")

    # Get live status from stream session
    from api.stream_routes import _sessions
    session = _sessions.get(creator_id)
    is_live = session.is_live if session else False

    return {
        "name": user.get("name", "Creator"),
        "handle": "@" + (user.get("creator_handle") or username).lstrip("@"),
        "bio": user.get("bio") or "AI-powered creator on Synthcast. My avatar goes live so I never miss a viewer.",
        "avatar_name": user.get("avatar_name") or f"AI {user.get('name', 'Creator')}",
        "photo_url": user.get("photo_url"),
        "is_live": is_live,
        "streams": total_sessions,
        "comments_handled": total_comments,
        "unique_viewers": total_viewers,
        "platforms": platforms,
        "tier": user.get("tier", "free"),
    }

# ── CREATOR PLATFORM SETTINGS ─────────────────────────────────────────────────

class PlatformSettings(BaseModel):
    creator_id: str
    youtube_api_key: Optional[str] = None
    youtube_video_id: Optional[str] = None
    youtube_channel_id: Optional[str] = None
    twitch_channel: Optional[str] = None
    twitch_token: Optional[str] = None
    tiktok_handle: Optional[str] = None

@app.post("/creator/platforms", tags=["creators"])
async def save_platform_settings(req: PlatformSettings):
    """Save creator platform credentials to their account."""
    from billing.db_auth_store import update_user
    def clean(v):
        return v.strip() if isinstance(v, str) else v
    updates = {}
    if req.youtube_api_key: updates["youtube_api_key"] = clean(req.youtube_api_key)
    if req.youtube_video_id: updates["youtube_video_id"] = clean(req.youtube_video_id)
    if req.youtube_channel_id: updates["youtube_channel_id"] = clean(req.youtube_channel_id)
    if req.twitch_channel: updates["twitch_channel"] = clean(req.twitch_channel)
    if req.twitch_token: updates["twitch_token"] = clean(req.twitch_token)
    if req.tiktok_handle: updates["tiktok_handle"] = clean(req.tiktok_handle)

    result = update_user(req.creator_id, **updates)
    if not result:
        raise HTTPException(404, "Creator not found.")
    return {"status": "saved"}


@app.get("/creator/setup-status/{creator_id}", tags=["creators"])
async def get_setup_status(creator_id: str):
    """Get creator setup status from PostgreSQL."""
    from billing.db_auth_store import get_user_by_id
    user = get_user_by_id(creator_id)
    if not user:
        raise HTTPException(404, "Creator not found.")
    
    missing = []
    if not user.get("elevenlabs_api_key"): missing.append("elevenlabs_api_key")
    if not user.get("elevenlabs_voice_id"): missing.append("elevenlabs_voice_id")
    if not user.get("openai_api_key"): missing.append("openai_api_key")
    
    return {
        "tier": user.get("tier", "free"),
        "missing_keys": missing,
        "ready_to_go_live": len(missing) == 0,
        "voice_configured": bool(user.get("elevenlabs_voice_id")),
        "avatar_configured": bool(user.get("heygen_avatar_id")),
        "platforms_configured": bool(user.get("twitch_token") or user.get("youtube_api_key")),
    }


@app.post("/creator/api-keys", tags=["creators"])
async def save_creator_api_keys(req: dict):
    """Save creator API keys to PostgreSQL (replaces broken billing endpoint)."""
    from billing.db_auth_store import update_user
    creator_id = req.get("creator_id")
    if not creator_id:
        raise HTTPException(400, "creator_id required")
    
    def clean(v):
        return v.strip() if isinstance(v, str) else v
    updates = {}
    if req.get("elevenlabs_api_key"): updates["elevenlabs_api_key"] = clean(req["elevenlabs_api_key"])
    if req.get("elevenlabs_voice_id"): updates["elevenlabs_voice_id"] = clean(req["elevenlabs_voice_id"])
    if req.get("openai_api_key"): updates["openai_api_key"] = clean(req["openai_api_key"])
    if req.get("heygen_api_key"): updates["heygen_api_key"] = clean(req["heygen_api_key"])
    if req.get("heygen_avatar_id"): updates["heygen_avatar_id"] = clean(req["heygen_avatar_id"])
    
    if not updates:
        return {"status": "no_changes"}
    
    result = update_user(creator_id, **updates)
    if not result:
        raise HTTPException(404, f"Creator '{creator_id}' not found in database.")
    
    return {"status": "saved", "updated": list(updates.keys())}


@app.get("/creator/platforms/{creator_id}", tags=["creators"])
async def get_platform_settings(creator_id: str):
    """Get creator platform settings."""
    from billing.db_auth_store import get_user_by_id
    user = get_user_by_id(creator_id)
    if not user:
        raise HTTPException(404, "Creator not found.")
    return {
        "youtube_configured": bool(user.get("youtube_api_key")),
        "twitch_configured": bool(user.get("twitch_channel") and user.get("twitch_token")),
        "tiktok_handle": user.get("tiktok_handle", ""),
        "youtube_video_id": user.get("youtube_video_id", ""),
        "youtube_channel_id": user.get("youtube_channel_id", ""),
        "twitch_channel": user.get("twitch_channel", ""),
    }


# ── CREATOR KNOWLEDGE BASE ────────────────────────────────────────────────────

class KnowledgeBase(BaseModel):
    creator_id: str
    creator_bio: Optional[str] = None
    creator_niche: Optional[str] = None
    creator_faq: Optional[str] = None
    signature_phrases: Optional[str] = None
    banned_words: Optional[str] = None
    speaking_style: Optional[str] = None

@app.post("/creator/knowledge", tags=["creators"])
async def save_knowledge_base(req: KnowledgeBase):
    """Save creator knowledge base."""
    from billing.db_auth_store import update_user
    def clean(v):
        return v.strip() if isinstance(v, str) else v
    updates = {}
    if req.creator_bio is not None: updates["creator_bio"] = clean(req.creator_bio)
    if req.creator_niche is not None: updates["creator_niche"] = clean(req.creator_niche)
    if req.creator_faq is not None: updates["creator_faq"] = clean(req.creator_faq)
    if req.signature_phrases is not None: updates["signature_phrases"] = clean(req.signature_phrases)
    if req.banned_words is not None: updates["banned_words"] = clean(req.banned_words)
    if req.speaking_style is not None: updates["speaking_style"] = clean(req.speaking_style)

    result = update_user(req.creator_id, **updates)
    if not result:
        raise HTTPException(404, "Creator not found.")
    return {"status": "saved"}

@app.get("/creator/knowledge/{creator_id}", tags=["creators"])
async def get_knowledge_base(creator_id: str):
    """Get creator knowledge base."""
    from billing.db_auth_store import get_user_by_id
    user = get_user_by_id(creator_id)
    if not user:
        raise HTTPException(404, "Creator not found.")
    return {
        "creator_bio": user.get("creator_bio", ""),
        "creator_niche": user.get("creator_niche", ""),
        "creator_faq": user.get("creator_faq", ""),
        "signature_phrases": user.get("signature_phrases", ""),
        "banned_words": user.get("banned_words", ""),
        "speaking_style": user.get("speaking_style", ""),
    }


# ── OBS OVERLAY, USAGE, STYLE ANALYSIS ───────────────────────────────────────

from fastapi import Request as _Request
from billing.auth import get_current_creator as _get_current_creator

OVERLAY_BASE = os.getenv("OVERLAY_BASE_URL", "https://synthcast.live").rstrip("/")
ANALYSIS_LIMITS = {
    "free": int(os.getenv("ANALYSIS_LIMIT_FREE", "2")),
    "creator": int(os.getenv("ANALYSIS_LIMIT_CREATOR", "15")),
    "pro": int(os.getenv("ANALYSIS_LIMIT_PRO", "60")),
}


def _overlay_payload(key: str) -> dict:
    return {"overlay_key": key, "url": OVERLAY_BASE + "/overlay.html?key=" + key}


@app.get("/creator/overlay", tags=["creators"])
async def get_overlay_link(creator=Depends(_get_current_creator)):
    """Return (and create on first use) the creator's private OBS Browser Source link."""
    from billing.db_auth_store import ensure_overlay_key
    key = ensure_overlay_key(creator.creator_id)
    if not key:
        raise HTTPException(404, "Creator not found.")
    return _overlay_payload(key)


@app.post("/creator/overlay/regenerate", tags=["creators"])
async def regenerate_overlay_link(creator=Depends(_get_current_creator)):
    """Rotate the overlay key (use if the link was shared by accident)."""
    from billing.db_auth_store import ensure_overlay_key
    from api import websocket_routes as ws_mod
    old = ensure_overlay_key(creator.creator_id)
    key = ensure_overlay_key(creator.creator_id, regenerate=True)
    if not key:
        raise HTTPException(404, "Creator not found.")
    ws_mod.overlay_key_cache.pop(old, None)
    return _overlay_payload(key)


@app.post("/creator/overlay/avatar", tags=["creators"])
async def set_overlay_avatar(req: dict, creator=Depends(_get_current_creator)):
    """Set (or clear) the image shown on the overlay avatar. https link or small data: image."""
    from billing.db_auth_store import update_user
    url = (req.get("photo_url") or "").strip()
    if url and not (url.startswith("https://") or url.startswith("data:image/")):
        raise HTTPException(400, "Use an https:// link to an image.")
    if len(url) > 400_000:
        raise HTTPException(400, "Image is too large. Use a link instead.")
    update_user(creator.creator_id, photo_url=url or None)
    return {"status": "saved"}


@app.get("/creator/usage", tags=["creators"])
async def get_creator_usage(creator=Depends(_get_current_creator)):
    from billing.db_auth_store import get_usage, get_user_by_id
    from api import websocket_routes as ws_mod
    user = get_user_by_id(creator.creator_id) or {}
    tier = (user.get("tier") or "free").lower()
    usage = get_usage(creator.creator_id)
    return {
        "tier": tier,
        "responses_used": usage["responses"],
        "responses_limit": ws_mod.plan_limit(creator.creator_id, tier),
        "analyses_used": usage["analyses"],
        "analyses_limit": ANALYSIS_LIMITS.get(tier, ANALYSIS_LIMITS["creator"]),
    }


@app.post("/creator/analyze-style", tags=["creators"])
async def analyze_speaking_style(request: _Request, filename: str = "sample.wav",
                                 creator=Depends(_get_current_creator)):
    """Learn a creator's speaking style from a recording.

    Body = raw audio bytes (the dashboard sends a 16 kHz mono WAV extracted in the
    browser, max 25 MB). Whisper transcribes it, GPT summarises how the creator speaks.
    Nothing is stored; the creator reviews the result and saves it to their Knowledge Base.
    """
    import httpx
    import json as _json
    from billing.db_auth_store import get_usage, increment_usage, get_user_by_id

    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "Style analysis is not configured on the server.")

    user = get_user_by_id(creator.creator_id) or {}
    tier = (user.get("tier") or "free").lower()
    limit = ANALYSIS_LIMITS.get(tier, ANALYSIS_LIMITS["creator"])
    if get_usage(creator.creator_id)["analyses"] >= limit:
        raise HTTPException(429, "Monthly style-analysis limit reached for your plan.")

    body = await request.body()
    if not body:
        raise HTTPException(400, "No audio received.")
    if len(body) > 25 * 1024 * 1024:
        raise HTTPException(413, "Recording is too large. Use a clip under about 12 minutes.")

    safe_name = "".join(c for c in filename if c.isalnum() or c in "._-")[:60] or "sample.wav"
    ctype = "audio/wav" if safe_name.lower().endswith(".wav") else "application/octet-stream"

    async with httpx.AsyncClient(timeout=120.0) as client:
        tr = await client.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers={"Authorization": "Bearer " + key},
            files={"file": (safe_name, body, ctype)},
            data={"model": "whisper-1"},
        )
        if tr.status_code != 200:
            raise HTTPException(502, "Transcription failed. Try a shorter or clearer recording.")
        transcript = (tr.json().get("text") or "").strip()
        if len(transcript) < 200:
            raise HTTPException(422, "Not enough speech detected. Use a recording with at least 30 seconds of you talking.")

        instruction = (
            "You analyse how a livestreamer speaks so an AI avatar can imitate them. "
            "Read the transcript and reply with JSON only, with keys: "
            "speaking_style (2-4 sentences, first person, covering tone, pace, sentence length, humor, "
            "how they address the audience, and any language mixing), "
            "signature_phrases (array of up to 8 short phrases or words they actually repeat, copied exactly), "
            "filler_words (array of up to 6 fillers they overuse), "
            "languages (array of language names heard). "
            "Only use what is in the transcript. Do not invent phrases."
        )
        an = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": "Bearer " + key},
            json={
                "model": "gpt-4o-mini",
                "response_format": {"type": "json_object"},
                "temperature": 0.3,
                "max_tokens": 600,
                "messages": [
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": transcript[:12000]},
                ],
            },
        )
        if an.status_code != 200:
            raise HTTPException(502, "Analysis failed. Please try again.")
        try:
            result = _json.loads(an.json()["choices"][0]["message"]["content"])
        except Exception:
            raise HTTPException(502, "Analysis returned an unreadable result. Please try again.")

    increment_usage(creator.creator_id, "analyses")
    return {
        "speaking_style": str(result.get("speaking_style", ""))[:1200],
        "signature_phrases": [str(x)[:60] for x in (result.get("signature_phrases") or [])][:8],
        "filler_words": [str(x)[:30] for x in (result.get("filler_words") or [])][:6],
        "languages": [str(x)[:30] for x in (result.get("languages") or [])][:5],
        "transcript_chars": len(transcript),
    }


# ── ADMIN ENDPOINTS ───────────────────────────────────────────────────────────

@app.get("/admin/creators", tags=["admin"])
async def admin_get_creators(admin_key: str = ""):
    """Get all creators with stats. Admin only."""
    if admin_key != os.getenv("ADMIN_KEY", "synthcast_admin_2026"):
        raise HTTPException(403, "Invalid admin key.")

    from billing.db_auth_store import list_all_users
    users = list_all_users()

    # Get session stats for each creator
    creator_stats = {}
    try:
        from api.analytics_routes import SessionLocal, StreamSession
        from sqlalchemy import func
        with SessionLocal() as db:
            results = db.query(
                StreamSession.creator_id,
                func.count(StreamSession.id).label("sessions"),
                func.sum(StreamSession.comments_processed).label("comments"),
            ).group_by(StreamSession.creator_id).all()
            for r in results:
                creator_stats[r.creator_id] = {
                    "sessions": r.sessions or 0,
                    "comments": r.comments or 0,
                }
    except Exception as e:
        print(f"[Admin] Stats error: {e}")

    creators = []
    for u in users:
        stats = creator_stats.get(u["creator_id"], {})
        creators.append({
            "creator_id": u["creator_id"],
            "name": u.get("name", ""),
            "email": u.get("email", ""),
            "tier": u.get("tier", "free"),
            "joined": u.get("created_at"),
            "sessions": stats.get("sessions", 0),
            "comments": stats.get("comments", 0),
        })

    # Sort by join date newest first
    creators.sort(key=lambda x: x["joined"] or 0, reverse=True)

    return {
        "total": len(creators),
        "creators": creators,
    }


@app.post("/admin/upgrade", tags=["admin"])
async def admin_upgrade_creator(
    creator_id: str,
    tier: str,
    admin_key: str = ""
):
    """Manually upgrade a creator's tier. Admin only."""
    if admin_key != os.getenv("ADMIN_KEY", "synthcast_admin_2026"):
        raise HTTPException(403, "Invalid admin key.")

    from billing.db_auth_store import update_user
    result = update_user(creator_id, tier=tier)
    if not result:
        raise HTTPException(404, "Creator not found.")

    return {"status": "upgraded", "creator_id": creator_id, "tier": tier}


# ── TEST ENDPOINT ─────────────────────────────────────────────────────────────

@app.post("/test/comment", tags=["dev"])
async def test_comment(text: str = "What's your favorite game?", username: str = "testuser"):
    """
    Quick test endpoint — no active session needed.
    Uses MockLLMClient and default brand kit.
    Great for checking the server is alive and the engine works.
    """
    from agent.llm_clients import MockLLMClient

    kit = BrandKit.default()
    engine = ResponseEngine(
        brand_kit=kit,
        llm_client=MockLLMClient(),
        memory_store=get_memory_store("memory"),
    )
    comment = IncomingComment(platform="test", username=username, text=text)
    response = engine.process(comment)

    if not response:
        return {"result": "skipped", "reason": "comment filtered"}

    return {
        "input": text,
        "username": username,
        "response": response.to_dict(),
        "note": "Using MockLLMClient — swap to openai for real responses",
    }
