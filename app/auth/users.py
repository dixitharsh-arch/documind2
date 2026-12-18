import sqlite3
import threading
from pathlib import Path


def is_postgres(target):
    return str(target).startswith(("postgresql://", "postgres://"))


class UserStore:
    """Users in a database. Only password hashes are stored.

    `target` is either a SQLite file path (or ":memory:") or a PostgreSQL URL.
    """

    def __init__(self, target="data/users.db"):
        self.postgres = is_postgres(target)
        if self.postgres:
            import psycopg

            self.psycopg = psycopg
            self.url = target
            with psycopg.connect(self.url) as db:  # commits and closes at the end
                db.execute(
                    "CREATE TABLE IF NOT EXISTS users ("
                    "id SERIAL PRIMARY KEY, "
                    "email TEXT UNIQUE NOT NULL, "
                    "password_hash TEXT NOT NULL)"
                )
            return

        if target != ":memory:":
            Path(target).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(target, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS users ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "email TEXT UNIQUE NOT NULL, "
                "password_hash TEXT NOT NULL)"
            )

    def create(self, email, password_hash):
        """Return the new user's id, or None if the email is taken."""
        email = email.strip().lower()
        if self.postgres:
            try:
                with self.psycopg.connect(self.url) as db:
                    row = db.execute(
                        "INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id",
                        (email, password_hash),
                    ).fetchone()
                return row[0]
            except self.psycopg.errors.UniqueViolation:
                return None
        try:
            with self.lock, self.db:
                cursor = self.db.execute(
                    "INSERT INTO users (email, password_hash) VALUES (?, ?)",
                    (email, password_hash),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def find(self, email):
        """Return (id, password_hash), or None."""
        email = email.strip().lower()
        if self.postgres:
            with self.psycopg.connect(self.url) as db:
                row = db.execute(
                    "SELECT id, password_hash FROM users WHERE email = %s", (email,)
                ).fetchone()
            return tuple(row) if row else None
        with self.lock:
            return self.db.execute(
                "SELECT id, password_hash FROM users WHERE email = ?", (email,)
            ).fetchone()