import os
import sqlite3
from pathlib import Path
from datetime import datetime


def get_db_path() -> str:
    return os.getenv("DATABASE_PATH", "/data/bot.db")


def connect():
    db_path = Path(get_db_path())
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = connect()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS issued_numbers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            issued_at TEXT NOT NULL,
            issued_by INTEGER NOT NULL,
            comment TEXT,
            cancelled INTEGER NOT NULL DEFAULT 0,
            cancelled_at TEXT,
            cancelled_by INTEGER,
            cancel_reason TEXT,
            UNIQUE(year, seq)
        );
        """
    )
    conn.close()


def next_number_transaction(user_id: int, now: datetime):
    conn = connect()
    cur = conn.cursor()

    cur.execute("BEGIN IMMEDIATE;")

    year = now.year
    cur.execute(
        """
        SELECT COALESCE(MAX(seq), 0) AS max_seq
        FROM issued_numbers
        WHERE year = ?;
        """,
        (year,),
    )
    max_seq = int(cur.fetchone()["max_seq"])
    seq = max_seq + 1

    issued_at_iso = now.isoformat(timespec="seconds")
    cur.execute(
        """
        INSERT INTO issued_numbers(year, seq, issued_at, issued_by)
        VALUES(?, ?, ?, ?);
        """,
        (year, seq, issued_at_iso, user_id),
    )

    conn.commit()
    conn.close()
    return year, seq, issued_at_iso


def set_comment(year: int, seq: int, comment: str):
    conn = connect()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE issued_numbers
        SET comment = ?
        WHERE year = ? AND seq = ?;
        """,
        (comment, year, seq),
    )
    conn.commit()
    conn.close()


def list_numbers(limit: int = 200):
    conn = connect()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT year, seq, issued_at, issued_by, comment, cancelled
        FROM issued_numbers
        ORDER BY year DESC, seq DESC
        LIMIT ?;
        """,
        (limit,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def cancel_last(year: int, admin_id: int, reason: str):
    conn = connect()
    cur = conn.cursor()
    cur.execute("BEGIN IMMEDIATE;")

    cur.execute(
        """
        SELECT seq, cancelled
        FROM issued_numbers
        WHERE year = ?
        ORDER BY seq DESC
        LIMIT 1;
        """,
        (year,),
    )
    row = cur.fetchone()
    if not row:
        conn.commit()
        conn.close()
        return None

    seq = int(row["seq"])
    if int(row["cancelled"]) == 1:
        conn.commit()
        conn.close()
        return None

    cancelled_at = datetime.now().isoformat(timespec="seconds")
    cur.execute(
        """
        UPDATE issued_numbers
        SET cancelled = 1,
            cancelled_at = ?,
            cancelled_by = ?,
            cancel_reason = ?
        WHERE year = ? AND seq = ?;
        """,
        (cancelled_at, admin_id, reason, year, seq),
    )

    conn.commit()
    conn.close()
    return (year, seq)
