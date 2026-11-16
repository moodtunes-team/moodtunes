import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import psycopg
import redis
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from db import get_conn, init_db

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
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

def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid or expired token")
    return {"id": int(payload["sub"]), "username": payload["username"]}

@app.get("/health")
def health():
    return {"status": "ok", "service": "gateway", "redis": r.ping()}

@app.post("/register", status_code=201)
def register(c: Credentials):
    if len(c.password) < 6:
        raise HTTPException(status_code=400, detail="password must be at least 6 characters")
    pw_hash = bcrypt.hashpw(c.password.encode(), bcrypt.gensalt()).decode()
    try:
        with get_conn() as conn:
            conn.execute("INSERT INTO users (username, password_hash) VALUES (%s, %s)",
                         (c.username, pw_hash))
    except psycopg.errors.UniqueViolation:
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
        row = conn.execute("SELECT mood FROM history WHERE job_id = %s AND user_id = %s",
                           (job_id, user["id"])).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="job not found")
        data = r.get(f"result:{job_id}")
        if data is None:
            raise HTTPException(status_code=404, detail="result expired")
        result = json.loads(data)
        if result["status"] == "done" and row["mood"] is None:
            conn.execute("UPDATE history SET mood = %s WHERE job_id = %s",
                         (result["mood"]["mood"], job_id))
    return result

@app.get("/history")
def history(user=Depends(current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT job_id, input_text, mood, status, created_at FROM history "
            "WHERE user_id = %s ORDER BY created_at DESC LIMIT 50",
            (user["id"],)).fetchall()
    return {"username": user["username"], "history": rows}

from fastapi.responses import FileResponse

@app.get("/")
def index():
    return FileResponse("static/index.html")
