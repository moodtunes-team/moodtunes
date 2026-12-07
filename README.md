# MoodTunes – Distributed Mood-Based Playlist Generator

CS-412/512A Distributed Systems · Term Project · Southern Illinois University Carbondale · Fall 2026

**Team:** Varnajosyula Naga Swetha Vishali · Sai Sriya Chundru · Amireddy Pallavi

MoodTunes lets a user describe how they feel in plain words ("I'm stressed about my exams") and returns a playlist of 10 songs that match that mood. Behind that simple idea is a distributed system: separate microservices for the API, mood detection and playlist matching, connected by a Redis job queue and protected by failure-handling patterns.

---

## Architecture

```mermaid
flowchart LR
    UI[Web page<br/>static/index.html] -->|REST + JWT| GW[API Gateway<br/>FastAPI :8000]
    GW -->|users, history, liked songs| DB[(MySQL)]
    GW -->|XADD job| RS[[Redis Stream<br/>'jobs']]
    RS -->|XREADGROUP<br/>consumer group| WK[Worker pool<br/>4 threads]
    WK -->|REST POST /detect| MS[Mood service<br/>DistilRoBERTa :8001]
    WK -->|REST GET /playlist/mood| PS[Playlist service<br/>nearest neighbours :8002]
    WK -->|result:job_id| RC[(Redis results)]
    WK -->|PUBLISH 'results'| PB((Pub/Sub))
    WK -->|update status, mood, songs| DB
    GW -->|GET result| RC
```

**One request, step by step**

1. The user types a mood on the web page and clicks *Get my playlist*.
2. The gateway checks the JWT, saves a `pending` row in the `history` table, puts a job on the Redis Stream and immediately returns **202 Accepted** with a `job_id`.
3. A worker in the `workers` consumer group takes the job (each job goes to exactly one worker).
4. The worker calls the **mood service** (text → emotion → mood) and then the **playlist service** (mood → 10 songs), through a circuit breaker and a bulkhead.
5. The worker stores the result in Redis for 1 hour, publishes "job done" on the `results` channel and updates the history row with the mood and the 10 songs.
6. The gateway **pushes** the result to the browser the moment the worker publishes it (Server-Sent Events on `GET /playlist/{job_id}/events`, fed by Redis Pub/Sub), so the browser does not poll. The user can like any song with the ♥ button.

---

## Features

- Free-text mood detection: happy, energetic, sad, calm
- 10-song playlists matched by audio features, different every time, no duplicate songs
- Asynchronous end to end: jobs are queued (202 Accepted) and results are pushed to the browser when ready (Server-Sent Events over Redis Pub/Sub)
- User accounts with JWT login and bcrypt password hashing; each user sees only their own data
- Mood history per user, with each past playlist saved and viewable again
- Liked songs: ♥ any song to keep it in a personal Liked songs list (no duplicates, can unlike)
- Language filter: choose a song language (13 options); the language is derived from each song's genre (for example k-pop → Korean, indian → Hindi)
- Lyrics link on every song (opens a Genius search for that song and artist)
- Failure handling: circuit breaker, bulkhead, timeouts, automatic Redis reconnect

---

## Technologies

| Layer | Technology |
|---|---|
| Language | Python 3.11 |
| Web framework / APIs | FastAPI, Uvicorn (REST) |
| Frontend | HTML, CSS, JavaScript (no framework) |
| Text emotion model | Hugging Face Transformers, `j-hartmann/emotion-english-distilroberta-base` (DistilRoBERTa) |
| Song matching | scikit-learn (StandardScaler, NearestNeighbors); Random Forest for validation |
| Data | pandas, Hugging Face `datasets` |
| Message broker | Redis 7: Streams, consumer groups, Pub/Sub |
| Database | MySQL 8 (PyMySQL driver); switched from PostgreSQL on the instructor's suggestion (issue #17) |
| Security | PyJWT (HS256), bcrypt |
| Deployment | Docker, Docker Compose (7 services, MySQL 8; PR #34) |
| Project management | GitHub Projects, Issues, Milestones, Pull Requests |

---

## Design patterns

| Pattern | Where |
|---|---|
| **Microservices** (distributed architecture) | Gateway, mood, playlist and worker run as separate processes communicating over the network |
| **API Gateway** | `src/gateway.py` is the single entry point for the web page |
| **Producer / Consumer** with a **consumer group** | Gateway produces jobs to the Redis Stream; the worker pool consumes them |
| **Publish / Subscribe** (Observer) | Finished jobs are announced on the Redis `results` channel |
| **Asynchronous request–reply** | `POST /playlist` returns 202 + job id; the client polls for the result |
| **Circuit Breaker** | `src/resilience.py` – opens after 3 failures, half-open trial after 15 s |
| **Bulkhead** | `src/resilience.py` – at most 2 concurrent calls to mood, 3 to playlist |
| **Repository** | `src/db.py` keeps all database access and the schema (users, history, liked_songs) in one module |
| **Strategy** | Mood detection and playlist matching sit behind fixed functions, so models can be swapped |
| **Token-based authentication** | JWT on every protected endpoint |

Consistency: user accounts are strongly consistent (written directly to the database); mood history is **eventually consistent** (saved as `pending`, completed by the worker).

---

## Data

**Spotify Tracks Dataset** – 114,000 tracks, 114 genres, 89,741 unique tracks after de-duplication.
Source: [Hugging Face](https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset) / [Kaggle](https://www.kaggle.com/datasets/maharshipandya/-spotify-tracks-dataset).

- Each song is labelled with a mood by splitting **valence** (how positive it sounds) and **energy** at their medians.
- A **Random Forest** trained on the other audio features (valence and energy left out) predicts the mood with **66 % accuracy** on a held-out 20 % test set (chance: 25 %).
- The playlist catalog keeps 34,739 popular songs (popularity ≥ 40, one copy per title + artist).

Full details: [`docs/DATASET.md`](docs/DATASET.md). A 50-row sample: [`data_sample/sample_tracks.csv`](data_sample/sample_tracks.csv). The full data files are not stored in Git.

---

## Project structure

```
src/
  gateway.py           API gateway: auth, jobs, history, liked songs, serves the web page
  db.py                database access (Repository)
  worker.py            worker pool: queue consumer, calls ML services
  resilience.py        CircuitBreaker and Bulkhead
  mood_service.py      mood service (FastAPI)
  text_mood.py         text → emotion → mood (DistilRoBERTa + keyword rules)
  playlist_service.py  playlist service (FastAPI)
  playlist.py          nearest-neighbour song matching
  download_data.py     downloads the dataset
  label_moods.py       labels songs with moods
  train_mood_model.py  trains and evaluates the Random Forest
  dataset_report.py    builds docs/DATASET.md
static/index.html      web page
docs/DATASET.md        dataset report
data_sample/           50-row data sample
```

---

## API

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/register` | – | Create an account |
| POST | `/login` | – | Returns a JWT (valid 24 h) |
| POST | `/playlist` | JWT | Submit mood text → 202 + `job_id` |
| GET | `/playlist/{job_id}` | JWT | `pending`, `done` (mood + songs) or `failed` |
| GET | `/history` | JWT | The user's last 50 moods, each with its playlist |
| GET | `/likes` | JWT | The user's liked songs |
| POST | `/likes` | JWT | Like a song (`track_id`, `track_name`, `artists`, `track_genre`) |
| DELETE | `/likes/{track_id}` | JWT | Unlike a song |
| GET | `/playlist/{job_id}/events?token=` | JWT in query | Server-Sent Events: pushes the result when ready |
| GET | `/languages` | – | Languages accepted by `POST /playlist` |
| GET | `/health` | – | Health check (every service has one) |

Internal: mood service `POST /detect` (port 8001), playlist service `GET /playlist/{mood}` (port 8002).

---

## Run it locally (macOS)

```bash
# 1. Environment
conda create -n moodtunes python=3.11 -y && conda activate moodtunes
pip install fastapi uvicorn redis httpx pandas scikit-learn joblib datasets transformers torch pymysql cryptography pyjwt bcrypt

# 2. Redis and MySQL
brew install redis mysql
brew services start redis && brew services start mysql
mysql -u root -e "CREATE DATABASE moodtunes; CREATE USER 'moodtunes'@'%' IDENTIFIED BY 'moodtunes'; GRANT ALL ON moodtunes.* TO 'moodtunes'@'%';"
python src/db.py   # creates the tables
# Settings come from DB_HOST, DB_PORT (default 3306), DB_USER, DB_PASSWORD, DB_NAME

# 3. Data and model
python src/download_data.py && python src/label_moods.py && python src/train_mood_model.py

# 4. Start the services (one terminal each, or in the background)
uvicorn mood_service:app --app-dir src --port 8001
uvicorn playlist_service:app --app-dir src --port 8002
python -u src/worker.py
uvicorn gateway:app --app-dir src --port 8000
```

Open <http://127.0.0.1:8000>, create an account and enter a mood.

**With Docker:** `docker compose up --build`, then open <http://localhost:8000>. Scale workers with `docker compose up -d --scale worker=3`.

---

## Defects, challenges and fixes

Real problems we hit while building and testing, and how each was fixed.

### Application defects

| # | Defect | Cause | Fix |
|---|---|---|---|
| 1 | The same song appeared twice in one playlist | The dataset lists one song under several genres (114,000 rows but only 89,741 unique tracks) | De-duplicated by `track_id`, then by `track_name` + `artists` when building the catalog |
| 2 | Risk of a misleading accuracy score | Mood labels are made from valence and energy, so using them as model inputs too would be label leakage (near-perfect but meaningless accuracy) | Removed valence and energy from the Random Forest inputs; honest accuracy is 66 % (chance 25 %) |
| 3 | Liked songs could not be saved | The playlist service returned songs without a unique id | Added `track_id` to every returned song; `UNIQUE (user_id, track_id)` stops duplicate likes |
| 4 | Old playlists disappeared from history after 1 hour | Results lived only in Redis with a 1 h expiry; MySQL stored just the mood | Worker now saves the 10 songs as JSON in the `history` row; the gateway falls back to it when Redis has expired |
| 5 | Existing databases broke after adding the songs column | Tables created earlier had no `songs` column | `init_db()` runs `ALTER TABLE history ADD COLUMN songs` and ignores "column already exists" (MySQL error 1060) |
| 6 | Registering an existing username crashed after the MySQL switch | The code still caught the PostgreSQL-specific `UniqueViolation` error | Now catches `pymysql.err.IntegrityError` and returns 409 "username already taken" |
| 7 | Documentation said 125 genres | Counted from a description, not from the data | Counted from the data: 114 genres; docs corrected |

### Distributed-system and environment problems

| # | Problem | Cause | Fix |
|---|---|---|---|
| 8 | Worker logs stayed empty when run in the background | Python buffers output when it is not writing to a terminal | Start the worker with `python -u` (unbuffered) |
| 9 | Gateway would not start: "address already in use" on port 8000 | An older gateway process was still running | Find and stop it with `lsof -ti :8000 \| xargs kill`; restart cleanly |
| 10 | Two workers were running at once, one with old code (found before the liked-songs test) | Restarting without stopping the old process; in a consumer group Redis splits jobs between all workers, so half the playlists would not have been saved | Stopped the old worker. Lesson: in a consumer group every worker must run the same version |
| 11 | MySQL "access denied" for root | Another MySQL server with an unknown password already used port 3306 on the laptop | Ran a separate MySQL instance on port 3307; all settings come from environment variables (`DB_PORT=3307`) so no code change was needed |
| 12 | If the mood service goes down, workers could wait on it forever | Calls to another service have no limit by default | 5 s timeouts plus a circuit breaker (opens after 3 failures, retries after 15 s); tested by stopping the mood service on purpose |
| 13 | Docker would not run on a Windows laptop | Virtual Machine Platform / WSL was not enabled | `wsl --install --no-distribution` and a reboot |
| 14 | Windows setup errors | PowerShell 5.1 does not accept `&&`; GitHub CLI login is per shell | Used `;` between commands; logged in again in each shell |
| 15 | Setup script failed on macOS | macOS ships bash 3.2, which mis-parses quotes inside `$(cat <<EOF)` | Rewrote it to read text with `read -r -d ''` |
| 16 | A commit landed directly on `main` | The branch step was skipped | Moved the commit to a feature branch and reset `main`; since then every change goes through a branch and a pull request |

---

## Changes from the original plan

| Original plan | What changed | Why |
|---|---|---|
| PostgreSQL database | **MySQL 8** (issue #17) | Instructor's suggestion; the Repository pattern in `db.py` kept the change to two files |
| Job recovery (re-claiming jobs from crashed workers) | **Removed** (issue #19) | Instructor's suggestion to keep the scope focused |
| History stored mood only | **History stores the full playlist**, plus a new **Liked songs** list (issue #36) | Users wanted to see old playlists again and keep favourites |
| Docker Compose for one-command start | **Finished late** (PR #34), switched to MySQL; 11 of 11 tests pass in Docker | Windows virtualization setup took longer than planned |
| Genre filter for playlists (issue #20) | **Not done** | Time; left as future work |

---

## Team and responsibilities

All three members are developers on the project. Each owns a set of modules.

| Member | Role | Modules owned |
|---|---|---|
| Varnajosyula Naga Swetha Vishali | Developer | Data pipeline and mood labelling, Random Forest validation, mood service, playlist service, Redis queue and worker pool, circuit breaker and bulkhead, liked songs and playlist history |
| Sai Sriya Chundru | Developer | API gateway, JWT/bcrypt security, MySQL database layer, web page |
| Amireddy Pallavi | Developer | Infrastructure: Dockerfile, Docker Compose, configurable service hosts (PR #34), Windows setup and testing |

Work is tracked on the [project board](https://github.com/orgs/moodtunes-team/projects/2); every change is linked to an issue and merged through a pull request.
