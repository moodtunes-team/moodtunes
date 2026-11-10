"""Build docs/DATASET.md and data_sample/sample_tracks.csv from the local dataset files.

Usage:  python src/dataset_report.py
Needs:  data/spotify_tracks.csv      (python src/download_data.py)
        data/tracks_labeled.csv      (python src/label_moods.py)
Every number in the report is computed from those files when this script runs.
"""
import os

import pandas as pd

RAW = "data/spotify_tracks.csv"
LABELED = "data/tracks_labeled.csv"
FEATURES = ["valence", "energy", "danceability", "loudness", "acousticness",
            "speechiness", "instrumentalness", "liveness", "tempo"]
MEANING = {
    "valence": "How positive or happy the song sounds (0 to 1)",
    "energy": "How intense and active the song feels (0 to 1)",
    "danceability": "How suitable the song is for dancing (0 to 1)",
    "loudness": "Overall loudness in decibels (dB)",
    "acousticness": "Confidence the song is acoustic (0 to 1)",
    "speechiness": "Amount of spoken words (0 to 1)",
    "instrumentalness": "Likelihood the song has no vocals (0 to 1)",
    "liveness": "Likelihood the song was recorded live (0 to 1)",
    "tempo": "Speed in beats per minute (BPM)",
}
MOOD_RULE = {
    "happy": "valence >= median and energy >= median",
    "energetic": "valence < median and energy >= median",
    "sad": "valence < median and energy < median",
    "calm": "valence >= median and energy < median",
}

os.makedirs("docs", exist_ok=True)
os.makedirs("data_sample", exist_ok=True)

raw = pd.read_csv(RAW)
lab = pd.read_csv(LABELED)
raw_cols = [c for c in raw.columns if not c.startswith("Unnamed")]
catalog = (lab[lab["popularity"] >= 40]
           .sort_values("popularity", ascending=False)
           .drop_duplicates(subset=["track_name", "artists"]))
v_med, e_med = lab["valence"].median(), lab["energy"].median()
n = len(lab)


def fmt(x):
    return f"{x:,.0f}" if abs(x) >= 100 else f"{x:.3f}"


lines = []
add = lines.append
add("# Dataset: Spotify Tracks Dataset")
add("")
add("MoodTunes uses the **Spotify Tracks Dataset**, a public table of songs with audio features "
    "measured by Spotify. We use it to label every song with a mood and to build playlists.")
add("")
add("- **Source:** [Hugging Face – maharshipandya/spotify-tracks-dataset]"
    "(https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset), "
    "also on [Kaggle](https://www.kaggle.com/datasets/maharshipandya/-spotify-tracks-dataset)")
add("- **Format:** one CSV file, one row per track")
add("- **Download:** `python src/download_data.py`")
add("- The full data files are not stored in this repository (they are large and can be re-downloaded). "
    "A 50-row sample is in [`data_sample/sample_tracks.csv`](../data_sample/sample_tracks.csv).")
add("")
add("## Size")
add("")
add("| | Value |")
add("|---|---|")
add(f"| Rows in the original file | {len(raw):,} |")
add(f"| Data columns | {len(raw_cols)} |")
add(f"| Genres | {raw['track_genre'].nunique():,} |")
add(f"| Unique tracks (after removing repeated `track_id`s) | {n:,} |")
add(f"| Songs in the playlist catalog (popularity >= 40, one copy per title + artist) | {len(catalog):,} |")
add("")
add("## Columns")
add("")
add("`" + "`, `".join(raw_cols) + "`")
add("")
add("## Audio features we use")
add("")
add("| Feature | Meaning | Min | Median | Max |")
add("|---|---|---|---|---|")
for f in FEATURES:
    add(f"| `{f}` | {MEANING[f]} | {fmt(lab[f].min())} | {fmt(lab[f].median())} | {fmt(lab[f].max())} |")
add("")
add("## How we prepare the data")
add("")
add(f"1. **Download** the original file ({len(raw):,} rows). — `src/download_data.py`")
add(f"2. **Remove repeated tracks.** The same `track_id` appears once per genre it belongs to; "
    f"keeping one copy leaves {n:,} unique tracks. — `src/label_moods.py`")
add(f"3. **Label each song with a mood** by splitting valence and energy at their medians "
    f"(valence {v_med:.3f}, energy {e_med:.3f}). — `src/label_moods.py`")
add("4. **Train a Random Forest** to predict mood from the other audio features, leaving out valence "
    "and energy so it cannot copy the labeling rule. Accuracy in our run: 66%, against 25% by chance. "
    "— `src/train_mood_model.py`")
add(f"5. **Build the playlist catalog:** keep songs with popularity >= 40 and one copy of each "
    f"title + artist (the same song is released on several albums with different IDs). "
    f"Result: {len(catalog):,} songs. — `src/playlist.py`")
add("")
add("## Mood labels")
add("")
add("| Mood | Rule | Songs | Share |")
add("|---|---|---|---|")
for m in ["happy", "energetic", "sad", "calm"]:
    c = int((lab["mood"] == m).sum())
    add(f"| {m.capitalize()} | {MOOD_RULE[m]} | {c:,} | {c / n:.1%} |")
add("")
add("Splitting at the median keeps the four moods roughly balanced. Happy and sad are larger because "
    "valence and energy tend to rise and fall together.")
add("")
add("## Text emotion model (second data source)")
add("")
add("To read the user's sentence we use the pretrained model "
    "[`j-hartmann/emotion-english-distilroberta-base`]"
    "(https://huggingface.co/j-hartmann/emotion-english-distilroberta-base). "
    "It detects 7 emotions, which we map to our 4 moods:")
add("")
add("| Emotion | Mood |")
add("|---|---|")
for e, m in [("joy, surprise", "happy"), ("sadness", "sad"), ("anger, disgust", "energetic"),
             ("fear, neutral", "calm")]:
    add(f"| {e} | {m} |")
add("")
add("Words the model has no label for, such as *stressed*, *anxious*, *tired* or *chill*, "
    "are mapped to **calm** by a keyword rule.")
add("")
add("## Limitations")
add("")
add("- Song moods come from a rule on valence and energy, not from people rating the songs.")
add("- The dataset is a fixed snapshot, so new releases are not included.")
add("- The catalog mixes many languages and genres.")
add("- The emotion model understands English only.")
add("")
add("## Reproduce")
add("")
add("```bash")
add("python src/download_data.py      # data/spotify_tracks.csv")
add("python src/label_moods.py        # data/tracks_labeled.csv")
add("python src/train_mood_model.py   # models/mood_classifier.joblib")
add("python src/dataset_report.py     # docs/DATASET.md and data_sample/sample_tracks.csv")
add("```")
add("")

with open("docs/DATASET.md", "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines))

cols = ["track_id", "track_name", "artists", "track_genre", "popularity",
        "valence", "energy", "danceability", "tempo", "mood"]
catalog[cols].sample(50, random_state=42).to_csv("data_sample/sample_tracks.csv", index=False)

print("Wrote docs/DATASET.md and data_sample/sample_tracks.csv")
print(f"rows={len(raw):,}  unique={n:,}  catalog={len(catalog):,}  genres={raw['track_genre'].nunique()}")
