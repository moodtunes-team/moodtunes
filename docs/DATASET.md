# Dataset: Spotify Tracks Dataset

MoodTunes uses the **Spotify Tracks Dataset**, a public table of songs with audio features measured by Spotify. We use it to label every song with a mood and to build playlists.

- **Source:** [Hugging Face – maharshipandya/spotify-tracks-dataset](https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset), also on [Kaggle](https://www.kaggle.com/datasets/maharshipandya/-spotify-tracks-dataset)
- **Format:** one CSV file, one row per track
- **Download:** `python src/download_data.py`
- The full data files are not stored in this repository (they are large and can be re-downloaded). A 50-row sample is in [`data_sample/sample_tracks.csv`](../data_sample/sample_tracks.csv).

## Size

| | Value |
|---|---|
| Rows in the original file | 114,000 |
| Data columns | 20 |
| Genres | 114 |
| Unique tracks (after removing repeated `track_id`s) | 89,741 |
| Songs in the playlist catalog (popularity >= 40, one copy per title + artist) | 34,739 |

## Columns

`track_id`, `artists`, `album_name`, `track_name`, `popularity`, `duration_ms`, `explicit`, `danceability`, `energy`, `key`, `loudness`, `mode`, `speechiness`, `acousticness`, `instrumentalness`, `liveness`, `valence`, `tempo`, `time_signature`, `track_genre`

## Audio features we use

| Feature | Meaning | Min | Median | Max |
|---|---|---|---|---|
| `valence` | How positive or happy the song sounds (0 to 1) | 0.000 | 0.457 | 0.995 |
| `energy` | How intense and active the song feels (0 to 1) | 0.000 | 0.676 | 1.000 |
| `danceability` | How suitable the song is for dancing (0 to 1) | 0.000 | 0.576 | 0.985 |
| `loudness` | Overall loudness in decibels (dB) | -49.531 | -7.185 | 4.532 |
| `acousticness` | Confidence the song is acoustic (0 to 1) | 0.000 | 0.188 | 0.996 |
| `speechiness` | Amount of spoken words (0 to 1) | 0.000 | 0.049 | 0.965 |
| `instrumentalness` | Likelihood the song has no vocals (0 to 1) | 0.000 | 0.000 | 1.000 |
| `liveness` | Likelihood the song was recorded live (0 to 1) | 0.000 | 0.132 | 1.000 |
| `tempo` | Speed in beats per minute (BPM) | 0.000 | 122 | 243 |

## How we prepare the data

1. **Download** the original file (114,000 rows). — `src/download_data.py`
2. **Remove repeated tracks.** The same `track_id` appears once per genre it belongs to; keeping one copy leaves 89,741 unique tracks. — `src/label_moods.py`
3. **Label each song with a mood** by splitting valence and energy at their medians (valence 0.457, energy 0.676). — `src/label_moods.py`
4. **Train a Random Forest** to predict mood from the other audio features, leaving out valence and energy so it cannot copy the labeling rule. Accuracy in our run: 66%, against 25% by chance. — `src/train_mood_model.py`
5. **Build the playlist catalog:** keep songs with popularity >= 40 and one copy of each title + artist (the same song is released on several albums with different IDs). Result: 34,739 songs. — `src/playlist.py`

## Mood labels

| Mood | Rule | Songs | Share |
|---|---|---|---|
| Happy | valence >= median and energy >= median | 26,359 | 29.4% |
| Energetic | valence < median and energy >= median | 18,630 | 20.8% |
| Sad | valence < median and energy < median | 26,152 | 29.1% |
| Calm | valence >= median and energy < median | 18,600 | 20.7% |

Splitting at the median keeps the four moods roughly balanced. Happy and sad are larger because valence and energy tend to rise and fall together.

## Text emotion model (second data source)

To read the user's sentence we use the pretrained model [`j-hartmann/emotion-english-distilroberta-base`](https://huggingface.co/j-hartmann/emotion-english-distilroberta-base). It detects 7 emotions, which we map to our 4 moods:

| Emotion | Mood |
|---|---|
| joy, surprise | happy |
| sadness | sad |
| anger, disgust | energetic |
| fear, neutral | calm |

Words the model has no label for, such as *stressed*, *anxious*, *tired* or *chill*, are mapped to **calm** by a keyword rule.

## Limitations

- Song moods come from a rule on valence and energy, not from people rating the songs.
- The dataset is a fixed snapshot, so new releases are not included.
- The catalog mixes many languages and genres.
- The emotion model understands English only.

## Reproduce

```bash
python src/download_data.py      # data/spotify_tracks.csv
python src/label_moods.py        # data/tracks_labeled.csv
python src/train_mood_model.py   # models/mood_classifier.joblib
python src/dataset_report.py     # docs/DATASET.md and data_sample/sample_tracks.csv
```
