"""Database access for MoodTunes (MySQL).

Repository pattern: all database access goes through get_conn(), so the gateway
and the worker never deal with the driver directly. conn.execute(sql, params)
returns a cursor whose rows are dictionaries.
"""
import os
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "moodtunes"),
    "password": os.getenv("DB_PASSWORD", "moodtunes"),
    "database": os.getenv("DB_NAME", "moodtunes"),
}


class Connection:
    """Thin wrapper so callers can write conn.execute(sql, params)."""

    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=None):
        cur = self.raw.cursor()
        cur.execute(sql, params)
        return cur


@contextmanager
def get_conn():
    """One transaction: commit on success, roll back on any error."""
    raw = pymysql.connect(**DB_CONFIG, cursorclass=DictCursor, autocommit=False, charset="utf8mb4")
    try:
        yield Connection(raw)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(64) NOT NULL UNIQUE,
        password_hash VARCHAR(100) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS history (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        job_id VARCHAR(32) NOT NULL UNIQUE,
        input_text TEXT NOT NULL,
        mood VARCHAR(16),
        status VARCHAR(16) NOT NULL DEFAULT 'pending',
        songs JSON NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )""",
    """CREATE TABLE IF NOT EXISTS liked_songs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        track_id VARCHAR(64) NOT NULL,
        track_name VARCHAR(255) NOT NULL,
        artists VARCHAR(512),
        track_genre VARCHAR(64),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_user_track (user_id, track_id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    )""",
]


def init_db():
    with get_conn() as conn:
        for stmt in SCHEMA:
            conn.execute(stmt)
    # Upgrade a history table created before the songs column existed
    try:
        with get_conn() as conn:
            conn.execute("ALTER TABLE history ADD COLUMN songs JSON NULL")
    except pymysql.err.OperationalError as e:
        if e.args[0] != 1060:  # 1060 = column already exists
            raise


if __name__ == "__main__":
    init_db()
    print("Tables ready: users, history, liked_songs")
