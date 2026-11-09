from fastapi import FastAPI, HTTPException
from playlist import recommend, TARGETS

app = FastAPI(title="MoodTunes - Playlist Service")

@app.get("/health")
def health():
    return {"status": "ok", "service": "playlist"}

@app.get("/playlist/{mood}")
def playlist(mood: str, n: int = 10):
    if mood not in TARGETS:
        raise HTTPException(status_code=400, detail=f"mood must be one of {list(TARGETS)}")
    songs = recommend(mood, n=n)
    return {"mood": mood, "songs": songs.to_dict(orient="records")}
