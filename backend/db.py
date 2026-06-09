import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from config import settings


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


@contextmanager
def get_conn():
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.database_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS usage (
                user_id INTEGER NOT NULL,
                month_key TEXT NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, month_key),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS query_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                question TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );
            """
        )


def login_or_register(email: str, invite_code: str) -> tuple[str, int, int]:
    email = email.strip().lower()
    if invite_code.strip() != settings.default_invite_code:
        raise ValueError("Invalid invite code.")

    with get_conn() as conn:
        row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if row is None:
            cur = conn.execute(
                "INSERT INTO users (email, created_at) VALUES (?, ?)",
                (email, _now_iso()),
            )
            user_id = cur.lastrowid
        else:
            user_id = row["id"]

        session_id = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (id, user_id, created_at) VALUES (?, ?, ?)",
            (session_id, user_id, _now_iso()),
        )

        month = _month_key()
        usage = conn.execute(
            "SELECT message_count FROM usage WHERE user_id = ? AND month_key = ?",
            (user_id, month),
        ).fetchone()
        count = usage["message_count"] if usage else 0
        remaining = max(0, settings.monthly_message_limit - count)
        return session_id, user_id, remaining


def get_session_user(session_id: str) -> int | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT user_id FROM sessions WHERE id = ?
            """,
            (session_id,),
        ).fetchone()
        return row["user_id"] if row else None


def get_messages_remaining(user_id: int) -> int:
    month = _month_key()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT message_count FROM usage WHERE user_id = ? AND month_key = ?",
            (user_id, month),
        ).fetchone()
        count = row["message_count"] if row else 0
        return max(0, settings.monthly_message_limit - count)


def check_and_increment_usage(user_id: int) -> int:
    month = _month_key()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT message_count FROM usage WHERE user_id = ? AND month_key = ?",
            (user_id, month),
        ).fetchone()
        count = row["message_count"] if row else 0
        if count >= settings.monthly_message_limit:
            raise PermissionError(
                f"Monthly limit of {settings.monthly_message_limit} messages reached."
            )
        if row is None:
            conn.execute(
                "INSERT INTO usage (user_id, month_key, message_count) VALUES (?, ?, 1)",
                (user_id, month),
            )
        else:
            conn.execute(
                """
                UPDATE usage SET message_count = message_count + 1
                WHERE user_id = ? AND month_key = ?
                """,
                (user_id, month),
            )
        return settings.monthly_message_limit - count - 1


def save_query(session_id: str, question: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO query_history (session_id, question, created_at)
            VALUES (?, ?, ?)
            """,
            (session_id, question, _now_iso()),
        )


def get_session_history(session_id: str, limit: int = 20) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT question, created_at FROM query_history
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
        return [{"question": r["question"], "created_at": r["created_at"]} for r in rows]
