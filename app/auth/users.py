import sqlite3
import threading
from pathlib import Path


class UserStore:
    """Users in a small SQLite database. Only password hashes are stored."""

    def __init__(self, path="data/users.db"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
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
        try:
            with self.lock, self.db:
                cursor = self.db.execute(
                    "INSERT INTO users (email, password_hash) VALUES (?, ?)",
                    (email.strip().lower(), password_hash),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None

    def find(self, email):
        """Return (id, password_hash), or None."""
        with self.lock:
            row = self.db.execute(
                "SELECT id, password_hash FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
        return row