import json
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import redis

from resilience import Bulkhead, BulkheadFullError, CircuitBreaker, CircuitOpenError
from db import get_conn

MOOD_URL = os.getenv("MOOD_URL", "http://127.0.0.1:8001")
PLAYLIST_URL = os.getenv("PLAYLIST_URL", "http://127.0.0.1:8002")
STREAM, GROUP = "jobs", "workers"
CONSUMER = f"worker-{socket.gethostname()}-{os.getpid()}"
POOL_SIZE = int(os.getenv("WORKER_THREADS", "4"))

r = redis.Redis(host=os.getenv("REDIS_HOST", "127.0.0.1"), decode_responses=True, socket_keepalive=True,
                health_check_interval=30, socket_timeout=10)

mood_breaker = CircuitBreaker("mood-service", failure_threshold=3, reset_timeout=15)
playlist_breaker = CircuitBreaker("playlist-service", failure_threshold=3, reset_timeout=15)
mood_bulkhead = Bulkhead("mood-service", max_concurrent=2)
playlist_bulkhead = Bulkhead("playlist-service", max_concurrent=3)

pool = ThreadPoolExecutor(max_workers=POOL_SIZE)
slots = threading.BoundedSemaphore(POOL_SIZE)

def setup():
    try:
        r.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except redis.ResponseError:
        pass  # group already exists

def call_mood(text):
    resp = httpx.post(f"{MOOD_URL}/detect", json={"text": text}, timeout=5)
    resp.raise_for_status()
    return resp.json()

def call_playlist(mood, language=None):
    params = {"language": language} if language else {}
    resp = httpx.get(f"{PLAYLIST_URL}/playlist/{mood}", params=params, timeout=5)
    if resp.status_code == 404:  # no songs for this mood + language: not a service failure
        return {"songs": [], "detail": resp.json().get("detail", "no songs found")}
    resp.raise_for_status()
    return resp.json()

def process(job):
    mood = mood_bulkhead.call(mood_breaker.call, call_mood, job["text"])
    language = job.get("language") or None
    pl = playlist_bulkhead.call(playlist_breaker.call, call_playlist, mood["mood"], language)
    if not pl["songs"]:
        raise LookupError(pl["detail"])
    return {"status": "done", "mood": mood, "language": language, "songs": pl["songs"]}

def handle(msg_id, job):
    job_id = job.get("job_id", "unknown")
    try:
        result = process(job)
    except LookupError as e:
        result = {"status": "failed", "error": str(e)}
    except (CircuitOpenError, BulkheadFullError) as e:
        result = {"status": "failed", "error": f"{e}: service busy or down, try again shortly"}
    except Exception as e:
        result = {"status": "failed", "error": str(e)}
    r.set(f"result:{job_id}", json.dumps(result), ex=3600)
    try:
        with get_conn() as conn:
            conn.execute("UPDATE history SET status = %s, mood = %s, songs = %s WHERE job_id = %s",
                         (result["status"], result.get("mood", {}).get("mood"), json.dumps(result.get("songs")) if result.get("songs") else None, job_id))
    except Exception as e:
        print(f"{CONSUMER} history update failed for {job_id}: {e}")
    r.publish("results", json.dumps({"job_id": job_id, "status": result["status"]}))
    r.xack(STREAM, GROUP, msg_id)
    print(f"{CONSUMER} finished {job_id}: {result['status']}"
          + (f" ({result['error']})" if result["status"] == "failed" else ""))

def run(msg_id, job):
    try:
        handle(msg_id, job)
    except Exception as e:
        print(f"{CONSUMER} error on {msg_id}: {e}")
    finally:
        slots.release()

print(f"{CONSUMER} waiting for jobs ({POOL_SIZE} threads)...")
while True:
    try:
        setup()
        while True:
            slots.acquire()  # only read a job when a thread is free
            try:
                resp = r.xreadgroup(GROUP, CONSUMER, {STREAM: ">"}, count=1, block=2000)
            except Exception:
                slots.release()
                raise
            if not resp:
                slots.release()
                continue
            for _, messages in resp:
                for msg_id, job in messages:
                    pool.submit(run, msg_id, job)
    except (redis.ConnectionError, redis.TimeoutError) as e:
        print(f"{CONSUMER} lost Redis connection ({e}); retrying in 2s")
        time.sleep(2)
