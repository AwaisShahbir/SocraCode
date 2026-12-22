import sqlite3
import os
from contextlib import contextmanager
from typing import Generator
from app.config import settings


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('student', 'instructor')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS classes (
    id TEXT PRIMARY KEY,
    instructor_id TEXT NOT NULL,
    name TEXT NOT NULL,
    join_code TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    FOREIGN KEY(instructor_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS enrollments (
    id TEXT PRIMARY KEY,
    class_id TEXT NOT NULL,
    student_id TEXT NOT NULL,
    enrolled_at TEXT NOT NULL,
    UNIQUE(class_id, student_id),
    FOREIGN KEY(class_id) REFERENCES classes(id) ON DELETE CASCADE,
    FOREIGN KEY(student_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS assignments (
    id TEXT PRIMARY KEY,
    class_id TEXT NOT NULL,
    title TEXT NOT NULL,
    language TEXT NOT NULL,
    description TEXT NOT NULL,
    starter_code TEXT NOT NULL DEFAULT '',
    reference_solution TEXT,
    constraints TEXT NOT NULL DEFAULT '',
    max_level_allowed INTEGER NOT NULL DEFAULT 4,
    created_at TEXT NOT NULL,
    FOREIGN KEY(class_id) REFERENCES classes(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY,
    user_id TEXT,
    assignment_id TEXT,
    language TEXT NOT NULL,
    source TEXT NOT NULL,
    code TEXT NOT NULL,
    error_text TEXT NOT NULL,
    category TEXT NOT NULL,
    concept TEXT NOT NULL,
    buggy_line INTEGER NOT NULL,
    confidence REAL NOT NULL,
    current_level INTEGER NOT NULL DEFAULT 0,
    max_level_allowed INTEGER NOT NULL DEFAULT 3,
    started_at TEXT NOT NULL,
    resolved_at TEXT,
    reflection TEXT,
    stdin TEXT,
    expected_output TEXT
);

CREATE TABLE IF NOT EXISTS hint_events (
    id TEXT PRIMARY KEY,
    attempt_id TEXT NOT NULL,
    level INTEGER NOT NULL,
    template_id TEXT NOT NULL,
    hint_text TEXT NOT NULL,
    shown_at TEXT NOT NULL,
    helpful INTEGER,
    FOREIGN KEY(attempt_id) REFERENCES attempts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS concept_stats (
    user_id TEXT NOT NULL,
    concept TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    hints_used INTEGER NOT NULL DEFAULT 0,
    resolved_count INTEGER NOT NULL DEFAULT 0,
    last_seen TEXT NOT NULL,
    PRIMARY KEY(user_id, concept)
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_classes_instructor_id ON classes(instructor_id);
CREATE INDEX IF NOT EXISTS idx_enrollments_student_id ON enrollments(student_id);
CREATE INDEX IF NOT EXISTS idx_assignments_class_id ON assignments(class_id);
CREATE INDEX IF NOT EXISTS idx_attempts_user_id ON attempts(user_id);
CREATE INDEX IF NOT EXISTS idx_attempts_assignment_id ON attempts(assignment_id);
CREATE INDEX IF NOT EXISTS idx_hint_events_attempt_id ON hint_events(attempt_id);
CREATE INDEX IF NOT EXISTS idx_concept_stats_user_id ON concept_stats(user_id);
"""


def init_db(db_path: str = settings.db_path) -> None:
    """Initialize the SQLite database schema."""
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        # Databases created before these columns existed get them added in place.
        existing = {row[1] for row in conn.execute("PRAGMA table_info(attempts)")}
        for column in ("stdin", "expected_output"):
            if column not in existing:
                conn.execute(f"ALTER TABLE attempts ADD COLUMN {column} TEXT")
        conn.commit()
    finally:
        conn.close()


@contextmanager
def get_db_connection(db_path: str = settings.db_path) -> Generator[sqlite3.Connection, None, None]:
    """Provide a transactional SQLite database connection."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
