"""MoodTunes API Gateway: the single entry point for the web page.

Handles login (JWT + bcrypt), accepts playlist requests and queues them in Redis,
returns results, and stores each user's mood history and liked songs in MySQL.
"""
import asyncio
import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import pymysql
import redis
import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from db import get_conn, init_db

JWT_SECRET = os.getenv("JWT_SECRET", "moodtunes-dev-secret-change-me-0123456789")
JWT_ALG = "HS256"
TOKEN_HOURS = 24

app = FastAPI(title="MoodTunes - API Gateway")
r = redis.Redis(host=os.getenv("REDIS_HOST", "127.0.0.1"), decode_responses=True)
ar = aioredis.Redis(host=os.getenv("REDIS_HOST", "127.0.0.1"), decode_responses=True)  # for pushed results
PUSH_TIMEOUT = 30  # seconds a browser waits for a pushed result

# Same list as playlist.LANGUAGES (the playlist service derives language from genre)
LANGUAGES = ["Chinese", "French", "German", "Hindi", "Japanese", "Korean", "Malay", "Persian",
             "Portuguese", "Spanish", "Swedish", "Turkish", "English / other"]
bearer = HTTPBearer()
init_db()


class Credentials(BaseModel):
    username: str
    password: str


class PlaylistRequest(BaseModel):
    text: str
    language: str | None = None


class Song(BaseModel):
    track_id: str
    track_name: str
    artists: str = ""
    track_genre: str = ""


def user_from_token(token: str):
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid or expired token")
    return {"id": int(payload["sub"]), "username": payload["username"]}


def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return user_from_token(creds.credentials)


@app.get("/health")
def health():
    return {"status": "ok", "service": "gateway", "redis": r.ping()}


# ---------------------------------------------------------------- accounts
@app.post("/register", status_code=201)
def register(c: Credentials):
    if len(c.password) < 6:
        raise HTTPException(status_code=400, detail="password must be at least 6 characters")
    pw_hash = bcrypt.hashpw(c.password.encode(), bcrypt.gensalt()).decode()
    try:
        with get_conn() as conn:
            conn.execute("INSERT INTO users (username, password_hash) VALUES (%s, %s)",
                         (c.username, pw_hash))
    except pymysql.err.IntegrityError:
        raise HTTPException(status_code=409, detail="username already taken")
    return {"message": "registered", "username": c.username}


@app.post("/login")
def login(c: Credentials):
    with get_conn() as conn:
        user = conn.execute("SELECT id, password_hash FROM users WHERE username = %s",
                            (c.username,)).fetchone()
    if not user or not bcrypt.checkpw(c.password.encode(), user["password_hash"].encode()):
        raise HTTPException(status_code=401, detail="wrong username or password")
    token = jwt.encode({
        "sub": str(user["id"]),
        "username": c.username,
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS),
    }, JWT_SECRET, algorithm=JWT_ALG)
    return {"access_token": token, "token_type": "bearer"}


# ---------------------------------------------------------------- playlists
@app.post("/playlist", status_code=202)
def create_playlist(req: PlaylistRequest, user=Depends(current_user)):
    if req.language and req.language not in LANGUAGES:
        raise HTTPException(status_code=400, detail=f"language must be one of {LANGUAGES}")
    job_id = uuid.uuid4().hex[:12]
    with get_conn() as conn:
        conn.execute("INSERT INTO history (user_id, job_id, input_text) VALUES (%s, %s, %s)",
                     (user["id"], job_id, req.text))
    r.set(f"result:{job_id}", json.dumps({"status": "pending"}), ex=3600)
    r.xadd("jobs", {"job_id": job_id, "text": req.text, "language": req.language or ""})
    return {"job_id": job_id, "status": "pending"}


@app.get("/playlist/{job_id}")
def get_playlist(job_id: str, user=Depends(current_user)):
    with get_conn() as conn:
        row = conn.execute("SELECT mood, songs FROM history WHERE job_id = %s AND user_id = %s",
                           (job_id, user["id"])).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="job not found")
        data = r.get(f"result:{job_id}")
        if data is None:
            # Redis result expired: fall back to the copy saved in history
            if row["songs"]:
                return {"status": "done", "mood": {"mood": row["mood"]}, "songs": json.loads(row["songs"])}
            raise HTTPException(status_code=404, detail="result expired")
        result = json.loads(data)
        if result["status"] == "done" and row["mood"] is None:
            conn.execute("UPDATE history SET status = 'done', mood = %s, songs = %s WHERE job_id = %s",
                         (result["mood"]["mood"], json.dumps(result["songs"]), job_id))
    return result


@app.get("/playlist/{job_id}/events")
async def playlist_events(job_id: str, token: str):
    """Asynchronous push: the server sends the result the moment the worker publishes it.

    Server-Sent Events. Browsers' EventSource cannot set headers, so the JWT comes as ?token=.
    """
    user = user_from_token(token)

    def owns_job():
        with get_conn() as conn:
            return conn.execute("SELECT 1 FROM history WHERE job_id = %s AND user_id = %s",
                                (job_id, user["id"])).fetchone() is not None
    if not await run_in_threadpool(owns_job):
        raise HTTPException(status_code=404, detail="job not found")

    async def stream():
        pubsub = ar.pubsub()
        await pubsub.subscribe("results")  # subscribe first, then check, so no result is missed
        try:
            data = await ar.get(f"result:{job_id}")
            if not data or json.loads(data)["status"] == "pending":
                loop = asyncio.get_running_loop()
                deadline = loop.time() + PUSH_TIMEOUT
                while True:
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if msg and json.loads(msg["data"]).get("job_id") == job_id:
                        break
                    if loop.time() > deadline:
                        yield "event: timeout\ndata: {}\n\n"
                        return
                    yield ": waiting\n\n"  # keeps the connection open
                data = await ar.get(f"result:{job_id}")
            yield f"event: result\ndata: {data}\n\n"
        finally:
            await pubsub.unsubscribe("results")
            await (pubsub.aclose() if hasattr(pubsub, "aclose") else pubsub.close())

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/languages")
def languages():
    return {"languages": LANGUAGES}


@app.get("/history")
def history(user=Depends(current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT job_id, input_text, mood, status, songs, created_at FROM history "
            "WHERE user_id = %s ORDER BY created_at DESC, id DESC LIMIT 50",
            (user["id"],)).fetchall()
    for row in rows:
        row["songs"] = json.loads(row["songs"]) if row["songs"] else []
    return {"username": user["username"], "history": rows}


# ---------------------------------------------------------------- liked songs
@app.get("/likes")
def list_likes(user=Depends(current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT track_id, track_name, artists, track_genre, created_at FROM liked_songs "
            "WHERE user_id = %s ORDER BY created_at DESC, id DESC",
            (user["id"],)).fetchall()
    return {"username": user["username"], "likes": rows}


@app.post("/likes", status_code=201)
def like_song(song: Song, user=Depends(current_user)):
    with get_conn() as conn:
        conn.execute(
            "INSERT IGNORE INTO liked_songs (user_id, track_id, track_name, artists, track_genre) "
            "VALUES (%s, %s, %s, %s, %s)",
            (user["id"], song.track_id, song.track_name, song.artists, song.track_genre))
    return {"liked": song.track_id}


@app.delete("/likes/{track_id}")
def unlike_song(track_id: str, user=Depends(current_user)):
    with get_conn() as conn:
        conn.execute("DELETE FROM liked_songs WHERE user_id = %s AND track_id = %s",
                     (user["id"], track_id))
    return {"unliked": track_id}


# ---------------------------------------------------------------- web page
@app.get("/")
def index():
    return FileResponse("static/index.html")
