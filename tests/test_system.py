"""Integration tests for MoodTunes. Run with all services up:  pytest -v tests/"""
import json
import time
import urllib.request as u
import uuid

GW, MOOD, PLAY = "http://127.0.0.1:8000", "http://127.0.0.1:8001", "http://127.0.0.1:8002"


def call(url, data=None, tok=None, method=None):
    h = {"Content-Type": "application/json"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    req = u.Request(url, data=json.dumps(data).encode() if data is not None else None, headers=h, method=method)
    try:
        resp = u.urlopen(req, timeout=30)
        return resp.status, json.load(resp)
    except u.HTTPError as e:
        return e.code, None


def new_user():
    name = "test_" + uuid.uuid4().hex[:8]
    call(GW + "/register", {"username": name, "password": "secret123"})
    return call(GW + "/login", {"username": name, "password": "secret123"})[1]["access_token"]


def songs_of(body):
    return body["songs"] if isinstance(body, dict) else body


def wait_done(job_id, tok, limit=30):
    for _ in range(limit * 2):
        code, body = call(GW + "/playlist/" + job_id, tok=tok)
        if body and body["status"] != "pending":
            return body
        time.sleep(0.5)
    raise AssertionError("job did not finish")


# ---------------------------------------------------------------- services
def test_all_services_healthy():
    for base in (GW, MOOD, PLAY):
        code, body = call(base + "/health")
        assert code == 200 and body["status"] == "ok"


# ---------------------------------------------------------------- mood service
def test_mood_detection_clear_sentences():
    cases = {"I am so happy and excited today": "happy",
             "I feel lonely and I miss my family": "sad",
             "I am furious at my landlord": "energetic"}
    for text, expected in cases.items():
        code, body = call(MOOD + "/detect", {"text": text})
        assert code == 200 and body["mood"] == expected, (text, body)


# ---------------------------------------------------------------- playlist service
def test_playlist_has_10_unique_songs_for_every_mood():
    for mood in ("happy", "energetic", "sad", "calm"):
        code, body = call(PLAY + "/playlist/" + mood)
        songs = songs_of(body)
        assert code == 200 and len(songs) == 10
        assert len({(s["track_name"], s["artists"]) for s in songs}) == 10  # no duplicates
        assert all("track_id" in s for s in songs)


def test_playlist_matches_mood_direction():
    happy = songs_of(call(PLAY + "/playlist/happy")[1])
    sad = songs_of(call(PLAY + "/playlist/sad")[1])
    avg = lambda songs, k: sum(s[k] for s in songs) / len(songs)
    assert avg(happy, "valence") > avg(sad, "valence")
    assert avg(happy, "energy") > avg(sad, "energy")


# ---------------------------------------------------------------- gateway: security
def test_duplicate_username_rejected():
    name = "dup_" + uuid.uuid4().hex[:8]
    assert call(GW + "/register", {"username": name, "password": "secret123"})[0] == 201
    assert call(GW + "/register", {"username": name, "password": "secret123"})[0] == 409


def test_short_password_rejected():
    assert call(GW + "/register", {"username": "x" + uuid.uuid4().hex[:6], "password": "123"})[0] == 400


def test_wrong_password_rejected():
    name = "pw_" + uuid.uuid4().hex[:8]
    call(GW + "/register", {"username": name, "password": "secret123"})
    assert call(GW + "/login", {"username": name, "password": "wrongpass"})[0] == 401


def test_protected_endpoints_need_token():
    assert call(GW + "/history")[0] in (401, 403)
    assert call(GW + "/likes")[0] in (401, 403)
    assert call(GW + "/history", tok="not-a-real-token")[0] == 401


# ---------------------------------------------------------------- end to end
def test_end_to_end_playlist_and_history():
    tok = new_user()
    code, body = call(GW + "/playlist", {"text": "so happy today"}, tok)
    assert code == 202 and body["status"] == "pending"
    result = wait_done(body["job_id"], tok)
    assert result["status"] == "done" and len(result["songs"]) == 10
    hist = call(GW + "/history", tok=tok)[1]["history"]
    assert hist[0]["job_id"] == body["job_id"] and len(hist[0]["songs"]) == 10


def test_users_cannot_see_each_others_jobs():
    tok_a, tok_b = new_user(), new_user()
    job = call(GW + "/playlist", {"text": "calm evening"}, tok_a)[1]["job_id"]
    assert call(GW + "/playlist/" + job, tok=tok_b)[0] == 404


def test_like_unlike_and_no_duplicate_likes():
    tok = new_user()
    job = call(GW + "/playlist", {"text": "great day"}, tok)[1]["job_id"]
    song = wait_done(job, tok)["songs"][0]
    body = {k: song[k] for k in ("track_id", "track_name", "artists", "track_genre")}
    call(GW + "/likes", body, tok)
    call(GW + "/likes", body, tok)
    assert len(call(GW + "/likes", tok=tok)[1]["likes"]) == 1
    call(GW + "/likes/" + song["track_id"], tok=tok, method="DELETE")
    assert call(GW + "/likes", tok=tok)[1]["likes"] == []


# ---------------------------------------------------------------- language and async push
def test_language_filter_returns_only_that_language():
    code, body = call(PLAY + "/playlist/happy?language=Korean")
    songs = songs_of(body)
    assert code == 200 and len(songs) > 0
    assert all(s["language"] == "Korean" for s in songs)


def test_unknown_language_rejected():
    tok = new_user()
    assert call(GW + "/playlist", {"text": "happy", "language": "Klingon"}, tok)[0] == 400


def test_result_is_pushed_without_polling():
    tok = new_user()
    job = call(GW + "/playlist", {"text": "so happy today", "language": "Spanish"}, tok)[1]["job_id"]
    resp = u.urlopen(f"{GW}/playlist/{job}/events?token={tok}", timeout=40)
    event = None
    for raw in resp:
        line = raw.decode().strip()
        if line.startswith("event:"):
            event = line.split(":", 1)[1].strip()
        elif line.startswith("data:") and event == "result":
            result = json.loads(line[5:])
            break
    resp.close()
    assert result["status"] == "done" and len(result["songs"]) > 0
    assert all(s["language"] == "Spanish" for s in result["songs"])


def test_push_needs_valid_token():
    tok = new_user()
    job = call(GW + "/playlist", {"text": "calm"}, tok)[1]["job_id"]
    assert call(f"{GW}/playlist/{job}/events?token=bad")[0] == 401
