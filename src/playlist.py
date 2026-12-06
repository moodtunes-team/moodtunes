import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors

AUDIO = ["valence", "energy", "danceability", "loudness", "acousticness",
         "speechiness", "instrumentalness", "tempo"]

# Target (valence, energy) for each mood: the clear, extreme version of that mood
TARGETS = {
    "happy":     (0.85, 0.85),
    "energetic": (0.25, 0.90),
    "sad":       (0.15, 0.25),
    "calm":      (0.60, 0.30),
}

songs = pd.read_csv("data/tracks_labeled.csv")
songs = songs[songs["popularity"] >= 40].sort_values("popularity", ascending=False).drop_duplicates(subset=["track_name", "artists"]).reset_index(drop=True)

scaler = StandardScaler()
scaled = scaler.fit_transform(songs[AUDIO])

def recommend(mood, n=10, pool=200):
    idx = songs.index[songs["mood"] == mood]
    target = songs.loc[idx, AUDIO].mean()
    target["valence"], target["energy"] = TARGETS[mood]
    target_scaled = scaler.transform(target.to_frame().T)
    nn = NearestNeighbors(n_neighbors=min(pool, len(idx))).fit(scaled[idx])
    _, nearest = nn.kneighbors(target_scaled)
    candidates = songs.loc[idx[nearest[0]]]
    return candidates.sample(n)[["track_id", "track_name", "artists", "track_genre", "valence", "energy"]]

if __name__ == "__main__":
    from text_mood import detect_mood
    print("Songs in catalog:", len(songs))
    for text in ["I'm stressed about my exams tomorrow",
                 "I miss my family back home"]:
        result = detect_mood(text)
        print(f"\n{text!r} -> {result['mood']}")
        print(recommend(result["mood"]).to_string(index=False))
