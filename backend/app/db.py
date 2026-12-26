"""SQLite storage. One connection, used from the event loop thread; every call is short."""

import json
import secrets
import sqlite3
import threading
import time
from typing import Any

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS folders (
  id TEXT PRIMARY KEY, path TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  pinned INTEGER NOT NULL DEFAULT 0, last_used_at REAL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS assets (
  id TEXT PRIMARY KEY, path TEXT NOT NULL, kind TEXT NOT NULL, width INTEGER, height INTEGER,
  has_alpha INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, meta TEXT);
CREATE INDEX IF NOT EXISTS assets_path ON assets(path);
CREATE TABLE IF NOT EXISTS workflows (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, graph TEXT NOT NULL, folder TEXT,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, workflow_id TEXT, name TEXT NOT NULL, graph TEXT NOT NULL,
  folder TEXT NOT NULL, status TEXT NOT NULL, total INTEGER NOT NULL DEFAULT 0, done INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, started_at REAL, finished_at REAL, error TEXT);
CREATE TABLE IF NOT EXISTS run_nodes (
  run_id TEXT NOT NULL, node_id TEXT NOT NULL, status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0,
  step INTEGER NOT NULL DEFAULT 0, steps INTEGER NOT NULL DEFAULT 0, outputs TEXT NOT NULL DEFAULT '[]',
  error TEXT, result TEXT, started_at REAL, finished_at REAL, PRIMARY KEY (run_id, node_id));
CREATE TABLE IF NOT EXISTS trash (
  id TEXT PRIMARY KEY, original_path TEXT NOT NULL, trash_path TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS video3d_projects (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, idea TEXT NOT NULL DEFAULT '',
  style TEXT NOT NULL DEFAULT 'stickman_light', aspect TEXT NOT NULL DEFAULT '9:16',
  duration REAL NOT NULL DEFAULT 8.0, fps INTEGER NOT NULL DEFAULT 24,
  assets TEXT NOT NULL DEFAULT '[]', script_json TEXT NOT NULL DEFAULT '[]',
  scene_code TEXT NOT NULL DEFAULT '', audio_asset TEXT,
  voice TEXT NOT NULL DEFAULT 'en-US-AndrewMultilingualNeural',
  voice_rate TEXT NOT NULL DEFAULT '+6%',
  bgm TEXT NOT NULL DEFAULT 'upbeat',
  hud INTEGER NOT NULL DEFAULT 1,
  captions INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'draft',
  progress REAL NOT NULL DEFAULT 0.0, error TEXT,
  video_path TEXT, thumb_path TEXT, sheet_path TEXT, folder TEXT, group_id TEXT,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
"""

_conn: sqlite3.Connection | None = None
_lock = threading.Lock()


def new_id() -> str:
    return secrets.token_urlsafe(9)


def init() -> None:
    global _conn
    config.APP_DIR.mkdir(parents=True, exist_ok=True)
    _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, isolation_level=None)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA journal_mode=WAL")
    _conn.execute("PRAGMA synchronous=NORMAL")
    _conn.execute("PRAGMA temp_store=MEMORY")
    _conn.execute("PRAGMA busy_timeout=5000")
    _conn.execute("PRAGMA foreign_keys=ON")
    _conn.executescript(SCHEMA)
    # Safe migration for databases that previously dropped runs.workflow_id.
    run_columns = {row["name"] for row in _conn.execute("PRAGMA table_info(runs)")}
    if "workflow_id" not in run_columns:
        _conn.execute("ALTER TABLE runs ADD COLUMN workflow_id TEXT")
    _conn.execute("CREATE INDEX IF NOT EXISTS runs_workflow ON runs(workflow_id, created_at)")
    node_columns = {row["name"] for row in _conn.execute("PRAGMA table_info(run_nodes)")}
    if "result" not in node_columns:
        _conn.execute("ALTER TABLE run_nodes ADD COLUMN result TEXT")
    v3d_columns = {row["name"] for row in _conn.execute("PRAGMA table_info(video3d_projects)")}
    for col, ddl in (
        ("voice", "TEXT NOT NULL DEFAULT 'en-US-AndrewMultilingualNeural'"),
        ("voice_rate", "TEXT NOT NULL DEFAULT '+6%'"),
        ("bgm", "TEXT NOT NULL DEFAULT 'upbeat'"),
        ("hud", "INTEGER NOT NULL DEFAULT 1"),
        ("group_id", "TEXT"),
    ):
        if col not in v3d_columns:
            _conn.execute(f"ALTER TABLE video3d_projects ADD COLUMN {col} {ddl}")


def execute(sql: str, params: tuple | dict = ()) -> sqlite3.Cursor:
    if _conn is None:
        raise RuntimeError("db.init() not called")
    with _lock:
        return _conn.execute(sql, params)


def one(sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
    row = execute(sql, params).fetchone()
    return dict(row) if row else None


def all_rows(sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in execute(sql, params).fetchall()]


# ---------- settings ----------
def get_setting(key: str, default: Any = None) -> Any:
    row = one("SELECT value FROM settings WHERE key = ?", (key,))
    return json.loads(row["value"]) if row else default


def set_setting(key: str, value: Any) -> None:
    execute("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))


# ---------- folders ----------
def upsert_folder(path: str, name: str, pinned: bool | None = None, touch: bool = False) -> dict[str, Any]:
    now = time.time()
    row = one("SELECT * FROM folders WHERE path = ?", (path,))
    if row is None:
        execute(
            "INSERT INTO folders(id, path, name, pinned, last_used_at, created_at) VALUES(?, ?, ?, ?, ?, ?)",
            (new_id(), path, name, int(bool(pinned)), now, now),
        )
    else:
        if pinned is not None:
            execute("UPDATE folders SET pinned = ? WHERE id = ?", (int(pinned), row["id"]))
        if touch:
            execute("UPDATE folders SET last_used_at = ? WHERE id = ?", (now, row["id"]))
    return one("SELECT * FROM folders WHERE path = ?", (path,))  # type: ignore[return-value]


# ---------- assets ----------
def insert_asset(path: str, kind: str, width: int, height: int, has_alpha: bool, meta: dict | None = None) -> dict[str, Any]:
    asset_id = new_id()
    execute(
        "INSERT INTO assets(id, path, kind, width, height, has_alpha, created_at, meta) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
        (asset_id, path, kind, width, height, int(has_alpha), time.time(), json.dumps(meta or {})),
    )
    return get_asset(asset_id)  # type: ignore[return-value]


def get_asset(asset_id: str) -> dict[str, Any] | None:
    row = one("SELECT * FROM assets WHERE id = ?", (asset_id,))
    if row:
        row["meta"] = json.loads(row["meta"] or "{}")
    return row


def find_upload(sha256: str) -> dict[str, Any] | None:
    """The newest upload with exactly these bytes, so the same picture isn't stored twice."""
    row = one(
        "SELECT id FROM assets WHERE kind = 'upload' AND json_extract(meta, '$.sha256') = ? ORDER BY created_at DESC LIMIT 1", (sha256,)
    )
    return get_asset(row["id"]) if row else None


def assets_by_ids(ids: list[str]) -> dict[str, dict[str, Any]]:
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = all_rows(f"SELECT * FROM assets WHERE id IN ({marks})", tuple(ids))
    for r in rows:
        r["meta"] = json.loads(r["meta"] or "{}")
    return {r["id"]: r for r in rows}


# ---------- 3D video projects ----------
def _decode_video3d(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    row["assets"] = json.loads(row["assets"] or "[]")
    row["script"] = json.loads(row.pop("script_json", "[]") or "[]")
    row["captions"] = bool(row["captions"])
    row["hud"] = bool(row.get("hud", 1))
    row["voice"] = row.get("voice") or "en-US-AndrewMultilingualNeural"
    row["voice_rate"] = row.get("voice_rate") or "+6%"
    row["bgm"] = row.get("bgm") or "upbeat"
    return row


def list_video3d() -> list[dict[str, Any]]:
    rows = all_rows("SELECT * FROM video3d_projects ORDER BY updated_at DESC")
    return [decoded for r in rows if (decoded := _decode_video3d(r)) is not None]


def list_video3d_group(group_id: str) -> list[dict[str, Any]]:
    rows = all_rows("SELECT * FROM video3d_projects WHERE group_id = ? ORDER BY created_at ASC", (group_id,))
    return [decoded for r in rows if (decoded := _decode_video3d(r)) is not None]


def get_video3d(project_id: str) -> dict[str, Any] | None:
    return _decode_video3d(one("SELECT * FROM video3d_projects WHERE id = ?", (project_id,)))


def insert_video3d(
    *,
    name: str,
    idea: str = "",
    style: str = "stickman_light",
    aspect: str = "9:16",
    duration: float = 8.0,
    fps: int = 24,
    assets: list[str] | None = None,
    script: list[dict[str, Any]] | None = None,
    scene_code: str = "",
    audio_asset: str | None = None,
    voice: str = "en-US-AndrewMultilingualNeural",
    voice_rate: str = "+6%",
    bgm: str = "upbeat",
    hud: bool = True,
    captions: bool = True,
    folder: str | None = None,
    group_id: str | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    pid = project_id or new_id()
    now = time.time()
    execute(
        """INSERT INTO video3d_projects(
            id, name, idea, style, aspect, duration, fps, assets, script_json, scene_code,
            audio_asset, voice, voice_rate, bgm, hud, captions, status, progress, error,
            video_path, thumb_path, sheet_path, folder, group_id, created_at, updated_at
        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', 0.0, NULL, NULL, NULL, NULL, ?, ?, ?, ?)""",
        (
            pid,
            name.strip()[:120] or "Untitled 3D Video",
            idea,
            style,
            aspect,
            float(duration),
            int(fps),
            json.dumps(assets or []),
            json.dumps(script or [], ensure_ascii=False),
            scene_code,
            audio_asset,
            voice,
            voice_rate,
            bgm,
            int(bool(hud)),
            int(bool(captions)),
            folder,
            group_id,
            now,
            now,
        ),
    )
    return get_video3d(pid)  # type: ignore[return-value]


def update_video3d(project_id: str, **fields: Any) -> dict[str, Any] | None:
    allowed = {
        "name",
        "idea",
        "style",
        "aspect",
        "duration",
        "fps",
        "assets",
        "script",
        "scene_code",
        "audio_asset",
        "voice",
        "voice_rate",
        "bgm",
        "hud",
        "captions",
        "status",
        "progress",
        "error",
        "video_path",
        "thumb_path",
        "sheet_path",
        "folder",
        "group_id",
    }
    sets: list[str] = []
    params: list[Any] = []
    for key, value in fields.items():
        if key not in allowed:
            continue
        if key == "assets":
            sets.append("assets = ?")
            params.append(json.dumps(value))
        elif key == "script":
            sets.append("script_json = ?")
            params.append(json.dumps(value, ensure_ascii=False))
        elif key in ("captions", "hud"):
            sets.append(f"{key} = ?")
            params.append(int(bool(value)))
        else:
            sets.append(f"{key} = ?")
            params.append(value)
    if not sets:
        return get_video3d(project_id)
    sets.append("updated_at = ?")
    params.append(time.time())
    params.append(project_id)
    execute(f"UPDATE video3d_projects SET {', '.join(sets)} WHERE id = ?", tuple(params))
    return get_video3d(project_id)


def delete_video3d(project_id: str) -> None:
    execute("DELETE FROM video3d_projects WHERE id = ?", (project_id,))


def recover_video3d() -> int:
    """Mark in-flight Video Studio projects as failed after a server restart."""
    if _conn is None:
        raise RuntimeError("db.init() not called")
    with _lock:
        cur = _conn.execute(
            """UPDATE video3d_projects
               SET status = 'failed', error = 'Interrupted by an app restart', updated_at = ?
               WHERE status IN ('scripting', 'generating', 'rendering')""",
            (time.time(),),
        )
        _conn.commit()
        return int(cur.rowcount or 0)
