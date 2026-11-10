"""Download the Spotify Tracks Dataset into data/spotify_tracks.csv.

Usage:  python src/download_data.py
Source: https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset
        (also on Kaggle: https://www.kaggle.com/datasets/maharshipandya/-spotify-tracks-dataset)
"""
import os

from datasets import load_dataset

os.makedirs("data", exist_ok=True)
df = load_dataset("maharshipandya/spotify-tracks-dataset")["train"].to_pandas()
df.to_csv("data/spotify_tracks.csv", index=False)
print("Saved data/spotify_tracks.csv:", df.shape[0], "rows,", df.shape[1], "columns")
