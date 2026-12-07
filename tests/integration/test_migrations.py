import json
import logging
import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config

from alembic import command


@pytest.fixture(autouse=True)
def restore_application_logger_state() -> Iterator[None]:
    logger = logging.getLogger("content_pipeline.application.steps.implementations")
    was_disabled = logger.disabled
    yield
    logger.disabled = was_disabled


STEP_IDS = (
    "input",
    "normalize_brief",
    "optimize_input",
    "generate_posts",
    "generate_image_prompts",
    "generate_image",
)


def test_upgrade_backfills_legacy_run_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = tmp_path / "legacy.db"
    monkeypatch.setenv("STUDIO_DATABASE_URL", f"sqlite+aiosqlite:///{database_path}")
    alembic_config = Config("alembic.ini")
    command.upgrade(alembic_config, "0001_studio_runs")

    with sqlite3.connect(database_path) as connection:
        for run_id in ("completed", "prepared", "failed", "partial"):
            connection.execute(
                "INSERT INTO runs (run_id, pipeline_version, config_snapshot, "
                "run_kind) "
                "VALUES (?, ?, ?, ?)",
                (run_id, 1, "{}", "full"),
            )
        for position, step_id in enumerate(STEP_IDS, start=1):
            state = json.dumps({"attempt": 1, "status": "succeeded"})
            connection.execute(
                "INSERT INTO run_steps "
                "(run_id, step_id, position, attempt, state) "
                "VALUES (?, ?, ?, ?, ?)",
                ("completed", step_id, position, 1, state),
            )
        connection.execute(
            "INSERT INTO run_steps (run_id, step_id, position, attempt, state) "
            "VALUES (?, ?, ?, ?, ?)",
            ("failed", "normalize_brief", 2, 1, json.dumps({"status": "failed"})),
        )
        connection.execute(
            "INSERT INTO run_steps (run_id, step_id, position, attempt, state) "
            "VALUES (?, ?, ?, ?, ?)",
            ("partial", "input", 1, 1, json.dumps({"status": "succeeded"})),
        )
    command.upgrade(alembic_config, "head")
    with sqlite3.connect(database_path) as connection:
        statuses = dict(connection.execute("SELECT run_id, status FROM runs"))

    assert statuses == {
        "completed": "succeeded",
        "prepared": "interrupted",
        "failed": "failed",
        "partial": "interrupted",
    }


def test_upgrade_preserves_legacy_records_and_links_existing_chat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = tmp_path / "original.db"
    copy = tmp_path / "copy.db"
    monkeypatch.setenv("STUDIO_DATABASE_URL", f"sqlite+aiosqlite:///{original}")
    config = Config("alembic.ini")
    command.upgrade(config, "0004_conversations")
    with sqlite3.connect(original) as connection:
        connection.execute(
            "INSERT INTO conversations (id, title) VALUES ('c', 'Legacy')"
        )
        connection.execute(
            "INSERT INTO chat_messages (conversation_id, role, content) "
            "VALUES ('c', 'user', 'existing text')"
        )
        connection.execute(
            "INSERT INTO runs (run_id, pipeline_version, config_snapshot, run_kind) "
            "VALUES ('old-run', 1, '{}', 'full')"
        )
        connection.execute(
            "INSERT INTO image_edits (artifact_id, media_type, source_artifact_id, "
            "source_media_type, prompt, mode) "
            "VALUES ('old-image', 'image/png', 'old-source', 'image/png', 'p', 'edit')"
        )
    shutil.copyfile(original, copy)
    monkeypatch.setenv("STUDIO_DATABASE_URL", f"sqlite+aiosqlite:///{copy}")
    command.upgrade(config, "head")
    with sqlite3.connect(copy) as connection:
        assert connection.execute("SELECT content FROM chat_messages").fetchall() == [
            ("existing text",)
        ]
        assert connection.execute("SELECT run_id FROM runs").fetchall() == [
            ("old-run",)
        ]
        assert connection.execute("SELECT artifact_id FROM image_edits").fetchall() == [
            ("old-image",)
        ]
        assert connection.execute(
            "SELECT conversation_id, kind, reference_id FROM conversation_events"
        ).fetchall() == [("c", "chat", "1")]
