"""MoodTunes API Gateway: the single entry point for the web page.

Handles login (JWT + bcrypt), accepts playlist requests and queues them in Redis,
returns results, and stores each user's mood history and liked songs in MySQL.
"""
import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import pymysql
import redis
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from db import get_conn, init_db

JWT_SECRET = os.getenv("JWT_SECRET", "moodtunes-dev-secret-change-me-0123456789")
JWT_ALG = "HS256"
TOKEN_HOURS = 24

app = FastAPI(title="MoodTunes - API Gateway")
r = redis.Redis(host=os.getenv("REDIS_HOST", "127.0.0.1"), decode_responses=True)
bearer = HTTPBearer()
init_db()


class Credentials(BaseModel):
    username: str
    password: str


class PlaylistRequest(BaseModel):
    text: str


class Song(BaseModel):
    track_id: str
    track_name: str
    artists: str = ""
    track_genre: str = ""


def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid or expired token")
    return {"id": int(payload["sub"]), "username": payload["username"]}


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
    job_id = uuid.uuid4().hex[:12]
    with get_conn() as conn:
        conn.execute("INSERT INTO history (user_id, job_id, input_text) VALUES (%s, %s, %s)",
                     (user["id"], job_id, req.text))
    r.set(f"result:{job_id}", json.dumps({"status": "pending"}), ex=3600)
    r.xadd("jobs", {"job_id": job_id, "text": req.text})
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
