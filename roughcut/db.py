from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from roughcut.config import db_path
from roughcut.models import Profile


class ProfileStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    name TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.commit()
        if not self.list_names():
            self.save(Profile.preset("솔로 기본", "solo"))
            self.save(Profile.preset("합방 기본", "collab"))

    def list_names(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name FROM profiles ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [r["name"] for r in rows]

    def get(self, name: str) -> Profile | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload FROM profiles WHERE name = ?", (name,)
            ).fetchone()
        if not row:
            return None
        return Profile.from_dict(json.loads(row["payload"]))

    def save(self, profile: Profile) -> None:
        payload = json.dumps(profile.to_dict(), ensure_ascii=False)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO profiles(name, payload, updated_at)
                VALUES(?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(name) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (profile.name, payload),
            )
            conn.commit()

    def delete(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM profiles WHERE name = ?", (name,))
            conn.commit()
