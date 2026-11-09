import pandas as pd

df = pd.read_csv("data/spotify_tracks.csv")
df = df.drop(columns=["Unnamed: 0"]).drop_duplicates(subset="track_id")

v_med = df["valence"].median()
e_med = df["energy"].median()

def mood(row):
    if row["valence"] >= v_med and row["energy"] >= e_med:
        return "happy"
    if row["valence"] < v_med and row["energy"] >= e_med:
        return "energetic"
    if row["valence"] < v_med and row["energy"] < e_med:
        return "sad"
    return "calm"

df["mood"] = df.apply(mood, axis=1)
df.to_csv("data/tracks_labeled.csv", index=False)

print("Songs after removing duplicates:", len(df))
print(f"Split points -> valence: {v_med:.3f}, energy: {e_med:.3f}")
print(df["mood"].value_counts())
