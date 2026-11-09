from fastapi import FastAPI
from pydantic import BaseModel
from text_mood import detect_mood

app = FastAPI(title="MoodTunes - Mood Service")

class MoodRequest(BaseModel):
    text: str

@app.get("/health")
def health():
    return {"status": "ok", "service": "mood"}

@app.post("/detect")
def detect(req: MoodRequest):
    return detect_mood(req.text)
