"""Camada de persistência (SQLite) do OrangeView."""
from __future__ import annotations

import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS cameras (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    source_url       TEXT    NOT NULL DEFAULT '',
    brand            TEXT    NOT NULL DEFAULT 'generic',
    ip               TEXT    NOT NULL DEFAULT '',
    rtsp_port        INTEGER,
    onvif_port       INTEGER,
    username         TEXT    NOT NULL DEFAULT '',
    password         TEXT    NOT NULL DEFAULT '',
    location         TEXT    NOT NULL DEFAULT '',
    enabled          INTEGER NOT NULL DEFAULT 1,
    audio            INTEGER NOT NULL DEFAULT 0,
    ptz              INTEGER NOT NULL DEFAULT 0,
    ptz_mode         TEXT    NOT NULL DEFAULT 'onvif',
    ptz_url_template TEXT    NOT NULL DEFAULT '',
    record           INTEGER NOT NULL DEFAULT 0,
    created_at       REAL    NOT NULL,
    -- v1.1: detecção de movimento por câmera ------------------------
    motion_enabled   INTEGER NOT NULL DEFAULT 1,
    motion_start     TEXT    NOT NULL DEFAULT '',   -- "22:00" ou "" (sempre)
    motion_end       TEXT    NOT NULL DEFAULT '',   -- "06:00" ou ""
    motion_zones     TEXT    NOT NULL DEFAULT ''    -- JSON [{x,y,w,h}] a ignorar
);

CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_id INTEGER NOT NULL,
    type      TEXT    NOT NULL,
    ts        REAL    NOT NULL,
    snapshot  TEXT    NOT NULL DEFAULT '',
    score     REAL    NOT NULL DEFAULT 0,
    message   TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS camera_shares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    brand TEXT NOT NULL,
    device_id TEXT NOT NULL DEFAULT '',
    sharer_name TEXT NOT NULL DEFAULT '',
    permission TEXT NOT NULL DEFAULT '',
    app_version TEXT NOT NULL DEFAULT '',
    expires_at REAL,
    invite_hash TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at REAL NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "motion_sensitivity": "0.012",   # fração do quadro que precisa mudar
    "motion_cooldown": "10",         # segundos entre eventos da mesma câmera
    "retention_days": "7",           # retenção de gravações/energia do disco
    "webhook_url": "",               # webhook opcional (n8n/Discord/genérico)
    "telegram_token": "",            # bot do Telegram (opcional)
    "telegram_chat_id": "",          # chat/grupo que recebe os alertas
}

# Colunas adicionadas após a v1.0 (migração automática de bancos antigos)
V1_1_COLUMNS = {
    "motion_enabled": "INTEGER NOT NULL DEFAULT 1",
    "motion_start":   "TEXT    NOT NULL DEFAULT ''",
    "motion_end":     "TEXT    NOT NULL DEFAULT ''",
    "motion_zones":   "TEXT    NOT NULL DEFAULT ''",
}


class Database:
    """SQLite simples e thread-safe (o backend usa threads para ffmpeg/OpenCV)."""

    def __init__(self, path):
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._migrate()
            for key, value in DEFAULT_SETTINGS.items():
                self._conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (key, value),
                )
            self._conn.commit()

    def _migrate(self) -> None:
        """Adiciona colunas novas em bancos criados pela v1.0."""
        existing = {r["name"] for r in
                    self.query("PRAGMA table_info(cameras)")}
        for col, decl in V1_1_COLUMNS.items():
            if col not in existing:
                self._conn.execute(f"ALTER TABLE cameras ADD COLUMN {col} {decl}")

    # ------------------------------------------------------------------ #
    def execute(self, sql: str, params: tuple = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur.lastrowid

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def query_one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # ------------------------------------------------------------------ #
    # Câmeras
    # ------------------------------------------------------------------ #
    def list_cameras(self) -> list[dict]:
        return self.query("SELECT * FROM cameras ORDER BY id")

    def get_camera(self, cam_id: int) -> dict | None:
        return self.query_one("SELECT * FROM cameras WHERE id = ?", (cam_id,))

    def insert_camera(self, cam: dict) -> int:
        return self.execute(
            """INSERT INTO cameras
               (name, source_url, brand, ip, rtsp_port, onvif_port, username,
                password, location, enabled, audio, ptz, ptz_mode,
                ptz_url_template, record, created_at,
                motion_enabled, motion_start, motion_end, motion_zones)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                cam["name"], cam.get("source_url", ""), cam.get("brand", "generic"),
                cam.get("ip", ""), cam.get("rtsp_port"), cam.get("onvif_port"),
                cam.get("username", ""), cam.get("password", ""),
                cam.get("location", ""), int(cam.get("enabled", True)),
                int(cam.get("audio", False)), int(cam.get("ptz", False)),
                cam.get("ptz_mode", "onvif"), cam.get("ptz_url_template", ""),
                int(cam.get("record", False)), time.time(),
                int(cam.get("motion_enabled", True)),
                cam.get("motion_start", ""), cam.get("motion_end", ""),
                cam.get("motion_zones_json", ""),
            ),
        )

    def update_camera(self, cam_id: int, cam: dict) -> None:
        self.execute(
            """UPDATE cameras SET
               name=?, source_url=?, brand=?, ip=?, rtsp_port=?, onvif_port=?,
               username=?, password=?, location=?, enabled=?, audio=?, ptz=?,
               ptz_mode=?, ptz_url_template=?, record=?,
               motion_enabled=?, motion_start=?, motion_end=?, motion_zones=?
               WHERE id=?""",
            (
                cam["name"], cam.get("source_url", ""), cam.get("brand", "generic"),
                cam.get("ip", ""), cam.get("rtsp_port"), cam.get("onvif_port"),
                cam.get("username", ""), cam.get("password", ""),
                cam.get("location", ""), int(cam.get("enabled", True)),
                int(cam.get("audio", False)), int(cam.get("ptz", False)),
                cam.get("ptz_mode", "onvif"), cam.get("ptz_url_template", ""),
                int(cam.get("record", False)),
                int(cam.get("motion_enabled", True)),
                cam.get("motion_start", ""), cam.get("motion_end", ""),
                cam.get("motion_zones_json", ""), cam_id,
            ),
        )

    def delete_camera(self, cam_id: int) -> None:
        self.execute("DELETE FROM cameras WHERE id = ?", (cam_id,))
        self.execute("DELETE FROM events WHERE camera_id = ?", (cam_id,))

    # ------------------------------------------------------------------ #
    # Convites de compartilhamento (o código secreto nunca é armazenado)
    # ------------------------------------------------------------------ #
    def list_shares(self) -> list[dict]:
        return self.query("SELECT id, brand, device_id, sharer_name, permission, app_version, expires_at, status, created_at FROM camera_shares ORDER BY id DESC")

    def insert_share(self, share: dict) -> int:
        return self.execute(
            "INSERT INTO camera_shares (brand, device_id, sharer_name, permission, app_version, expires_at, invite_hash, status, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (share["brand"], share.get("device_id", ""), share.get("sharer_name", ""), share.get("permission", ""), share.get("app_version", ""), share.get("expires_at"), share["invite_hash"], "expired" if share.get("expired") else "pending", time.time()),
        )

    def delete_share(self, share_id: int) -> None:
        self.execute("DELETE FROM camera_shares WHERE id = ?", (share_id,))

    # ------------------------------------------------------------------ #
    # Eventos
    # ------------------------------------------------------------------ #
    def insert_event(self, camera_id: int, ev_type: str, message: str = "",
                     snapshot: str = "", score: float = 0.0) -> int:
        return self.execute(
            "INSERT INTO events (camera_id, type, ts, snapshot, score, message) "
            "VALUES (?,?,?,?,?,?)",
            (camera_id, ev_type, time.time(), snapshot, score, message),
        )

    def list_events(self, camera_id: int | None = None, ev_type: str | None = None,
                    limit: int = 100) -> list[dict]:
        sql = ("SELECT e.*, c.name AS camera_name FROM events e "
               "LEFT JOIN cameras c ON c.id = e.camera_id WHERE 1=1")
        params: list = []
        if camera_id:
            sql += " AND e.camera_id = ?"
            params.append(camera_id)
        if ev_type:
            sql += " AND e.type = ?"
            params.append(ev_type)
        sql += " ORDER BY e.ts DESC LIMIT ?"
        params.append(int(limit))
        return self.query(sql, tuple(params))

    def delete_event(self, event_id: int) -> None:
        self.execute("DELETE FROM events WHERE id = ?", (event_id,))

    def prune_events(self, days: int) -> None:
        cutoff = time.time() - days * 86400
        self.execute("DELETE FROM events WHERE ts < ?", (cutoff,))

    def count_events_since(self, ts: float) -> int:
        row = self.query_one("SELECT COUNT(*) AS n FROM events WHERE ts >= ?", (ts,))
        return int(row["n"]) if row else 0

    def count_events_by_type(self, ts: float) -> dict:
        rows = self.query(
            "SELECT type, COUNT(*) AS n FROM events WHERE ts >= ? "
            "GROUP BY type", (ts,))
        return {r["type"]: int(r["n"]) for r in rows}

    # ------------------------------------------------------------------ #
    # Configurações
    # ------------------------------------------------------------------ #
    def get_settings(self) -> dict:
        rows = self.query("SELECT key, value FROM settings")
        return {r["key"]: r["value"] for r in rows}

    def set_setting(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )

    def get_setting(self, key: str, default: str = "") -> str:
        row = self.query_one("SELECT value FROM settings WHERE key = ?", (key,))
        return row["value"] if row else default
