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

# The dataset has no language column, so we take the language from the song's genre.
# Genres not listed here are mostly English-language or instrumental.
GENRE_LANGUAGE = {
    "k-pop": "Korean",
    "j-pop": "Japanese", "j-rock": "Japanese", "j-idol": "Japanese", "j-dance": "Japanese", "anime": "Japanese",
    "indian": "Hindi", "pop-film": "Hindi",
    "spanish": "Spanish", "latin": "Spanish", "latino": "Spanish", "reggaeton": "Spanish",
    "salsa": "Spanish", "tango": "Spanish",
    "brazil": "Portuguese", "mpb": "Portuguese", "forro": "Portuguese", "pagode": "Portuguese",
    "sertanejo": "Portuguese", "samba": "Portuguese",
    "french": "French", "german": "German", "turkish": "Turkish", "swedish": "Swedish",
    "iranian": "Persian", "malay": "Malay", "cantopop": "Chinese", "mandopop": "Chinese",
}
DEFAULT_LANGUAGE = "English / other"
LANGUAGES = sorted(set(GENRE_LANGUAGE.values())) + [DEFAULT_LANGUAGE]

songs = pd.read_csv("data/tracks_labeled.csv")
songs = songs[songs["popularity"] >= 40].sort_values("popularity", ascending=False).drop_duplicates(subset=["track_name", "artists"]).reset_index(drop=True)
songs["language"] = songs["track_genre"].map(GENRE_LANGUAGE).fillna(DEFAULT_LANGUAGE)

scaler = StandardScaler()
scaled = scaler.fit_transform(songs[AUDIO])

def recommend(mood, n=10, pool=200, language=None):
    """Up to n songs near the mood's target; only songs in `language` if one is given."""
    in_mood = songs["mood"] == mood
    idx = songs.index[in_mood & (songs["language"] == language)] if language else songs.index[in_mood]
    if len(idx) == 0:
        return songs.iloc[0:0][["track_id", "track_name", "artists", "track_genre", "language", "valence", "energy"]]
    target = songs.loc[in_mood, AUDIO].mean()
    target["valence"], target["energy"] = TARGETS[mood]
    target_scaled = scaler.transform(target.to_frame().T)
    nn = NearestNeighbors(n_neighbors=min(pool, len(idx))).fit(scaled[idx])
    _, nearest = nn.kneighbors(target_scaled)
    candidates = songs.loc[idx[nearest[0]]]
    return candidates.sample(min(n, len(candidates)))[
        ["track_id", "track_name", "artists", "track_genre", "language", "valence", "energy"]]

if __name__ == "__main__":
    from text_mood import detect_mood
    print("Songs in catalog:", len(songs))
    for text in ["I'm stressed about my exams tomorrow",
                 "I miss my family back home"]:
        result = detect_mood(text)
        print(f"\n{text!r} -> {result['mood']}")
        print(recommend(result["mood"]).to_string(index=False))
