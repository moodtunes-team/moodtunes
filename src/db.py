import os
import psycopg
from psycopg.rows import dict_row

DB_URL = os.getenv("DATABASE_URL", "dbname=moodtunes")

def get_conn():
    return psycopg.connect(DB_URL, row_factory=dict_row)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS history (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    job_id TEXT UNIQUE NOT NULL,
    input_text TEXT NOT NULL,
    mood TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT now()
);
"""

def init_db():
    with get_conn() as conn:
        conn.execute(SCHEMA)

if __name__ == "__main__":
    init_db()
    print("Tables ready: users, history")
