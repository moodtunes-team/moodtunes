"""Measures MoodTunes with real numbers (services must be running).

1. Mood detection accuracy on 24 hand-labelled sentences
2. Playlist quality: 50 playlists per mood vs the mood's valence/energy region
3. Load test: 40 users submitting at once through the gateway
Usage: python src/evaluate.py
"""
import json
import statistics
import time
import urllib.request as u
import uuid
from concurrent.futures import ThreadPoolExecutor

GW, MOOD, PLAY = "http://127.0.0.1:8000", "http://127.0.0.1:8001", "http://127.0.0.1:8002"
MEDIAN_VALENCE, MEDIAN_ENERGY = 0.457, 0.676  # same split used to label the dataset
REGION = {"happy": (True, True), "energetic": (False, True), "sad": (False, False), "calm": (True, False)}


def call(url, data=None, tok=None):
    h = {"Content-Type": "application/json"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    req = u.Request(url, data=json.dumps(data).encode() if data is not None else None, headers=h)
    return json.load(u.urlopen(req, timeout=60))


SENTENCES = {
    "happy": ["I got the job, I am so happy", "Best day ever with my friends", "I passed all my exams, feeling great",
              "So excited for the weekend trip", "My sister had a baby, I am overjoyed", "Everything is going well today"],
    "sad": ["I miss home so much", "I feel lonely tonight", "My best friend moved away and I am heartbroken",
            "I failed my test and feel down", "It has been a gloomy, sad week", "I lost my grandmother last year and still cry"],
    "energetic": ["I am so angry at the traffic", "This is so unfair, I am furious", "I am sick of people lying to me",
                  "My roommate broke my laptop and I am mad", "I hate waiting in long lines", "That rude customer made me so irritated"],
    "calm": ["I am stressed about my exams", "Just relaxing at home with tea", "A quiet evening reading a book",
             "I am nervous about my interview tomorrow", "Sitting by the lake, nothing to do", "Just a normal day at the office"],
}


def mood_accuracy():
    print("\n1. MOOD DETECTION (24 hand-labelled sentences)")
    correct, rows = 0, []
    for expected, texts in SENTENCES.items():
        hits = 0
        for t in texts:
            got = call(MOOD + "/detect", {"text": t})["mood"]
            hits += got == expected
            if got != expected:
                rows.append(f"   miss: '{t}' -> {got} (expected {expected})")
        correct += hits
        print(f"   {expected:<10} {hits}/6")
    print(f"   overall    {correct}/24 = {correct / 24:.0%}")
    print("\n".join(rows))


def playlist_quality(n=50):
    print(f"\n2. PLAYLIST QUALITY ({n} playlists per mood, 10 songs each)")
    print("   mood       avg valence  avg energy  in mood region  dup in playlist  unique songs seen")
    for mood, (hi_v, hi_e) in REGION.items():
        songs_all, inside, dups, ids = [], 0, 0, set()
        for _ in range(n):
            body = call(PLAY + "/playlist/" + mood)
            songs = body["songs"] if isinstance(body, dict) else body
            dups += 10 - len({(s["track_name"], s["artists"]) for s in songs})
            for s in songs:
                songs_all.append(s)
                ids.add(s["track_id"])
                inside += ((s["valence"] >= MEDIAN_VALENCE) == hi_v) and ((s["energy"] >= MEDIAN_ENERGY) == hi_e)
        v = statistics.mean(s["valence"] for s in songs_all)
        e = statistics.mean(s["energy"] for s in songs_all)
        print(f"   {mood:<10} {v:>11.2f} {e:>11.2f} {inside / len(songs_all):>15.0%} {dups:>16} {len(ids):>18}")


def load_test(users=40):
    print(f"\n3. LOAD TEST ({users} users submit at the same time through the gateway)")
    toks = []
    for _ in range(users):
        name = "load_" + uuid.uuid4().hex[:8]
        call(GW + "/register", {"username": name, "password": "secret123"})
        toks.append(call(GW + "/login", {"username": name, "password": "secret123"})["access_token"])

    def one(tok):
        t0 = time.time()
        job = call(GW + "/playlist", {"text": "feeling good today"}, tok)["job_id"]
        accepted = time.time() - t0
        while True:
            r = call(GW + "/playlist/" + job, tok=tok)
            if r["status"] != "pending":
                return accepted, time.time() - t0, r["status"]
            time.sleep(0.2)

    start = time.time()
    with ThreadPoolExecutor(max_workers=users) as pool:
        res = list(pool.map(one, toks))
    total = time.time() - start
    acc = sorted(r[0] for r in res)
    e2e = sorted(r[1] for r in res)
    done = sum(r[2] == "done" for r in res)
    p95 = lambda xs: xs[int(len(xs) * 0.95) - 1]
    print(f"   completed       {done}/{users}")
    print(f"   202 accepted    median {statistics.median(acc) * 1000:.0f} ms, p95 {p95(acc) * 1000:.0f} ms")
    print(f"   playlist ready  median {statistics.median(e2e):.2f} s, p95 {p95(e2e):.2f} s, max {e2e[-1]:.2f} s")
    print(f"   throughput      {users / total:.1f} playlists/s (total {total:.1f} s)")


if __name__ == "__main__":
    mood_accuracy()
    playlist_quality()
    load_test()
