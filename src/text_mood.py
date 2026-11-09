from transformers import pipeline

MODEL = "j-hartmann/emotion-english-distilroberta-base"

EMOTION_TO_MOOD = {
    "joy": "happy",
    "surprise": "happy",
    "sadness": "sad",
    "anger": "energetic",
    "disgust": "energetic",
    "fear": "calm",
    "neutral": "calm",
}

# Emotions the model has no label for: map them to calm directly
CALM_KEYWORDS = ["stress", "anxious", "anxiety", "nervous", "worried",
                 "overwhelm", "tired", "exhausted", "relax", "chill",
                 "calm", "peaceful", "sleepy"]

_classifier = pipeline("text-classification", model=MODEL)

def detect_mood(text):
    lowered = text.lower()
    for word in CALM_KEYWORDS:
        if word in lowered:
            return {"emotion": "keyword:" + word, "confidence": 1.0, "mood": "calm"}

    result = _classifier(text)[0]
    emotion = result["label"]
    return {
        "emotion": emotion,
        "confidence": round(result["score"], 3),
        "mood": EMOTION_TO_MOOD[emotion],
    }

if __name__ == "__main__":
    tests = [
        "I just got an A on my exam, so happy!",
        "I miss my family back home",
        "I'm so angry at my group project team",
        "I'm stressed about my exams tomorrow",
        "Just chilling on a Sunday",
    ]
    for t in tests:
        print(f"{t!r:45} -> {detect_mood(t)}")
