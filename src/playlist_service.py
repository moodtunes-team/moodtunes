from fastapi import FastAPI, HTTPException
from playlist import LANGUAGES, TARGETS, recommend

app = FastAPI(title="MoodTunes - Playlist Service")

@app.get("/health")
def health():
    return {"status": "ok", "service": "playlist"}

@app.get("/languages")
def languages():
    return {"languages": LANGUAGES}

@app.get("/playlist/{mood}")
def playlist(mood: str, n: int = 10, language: str | None = None):
    if mood not in TARGETS:
        raise HTTPException(status_code=400, detail=f"mood must be one of {list(TARGETS)}")
    if language and language not in LANGUAGES:
        raise HTTPException(status_code=400, detail=f"language must be one of {LANGUAGES}")
    songs = recommend(mood, n=n, language=language)
    if songs.empty:
        raise HTTPException(status_code=404, detail=f"no {mood} songs in {language}")
    return {"mood": mood, "language": language, "songs": songs.to_dict(orient="records")}
