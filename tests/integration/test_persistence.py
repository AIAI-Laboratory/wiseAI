import asyncio
import base64
import json

import pytest
from sqlalchemy import select

from content_pipeline.domain.runs import ArtifactRef
from content_pipeline.infrastructure.persistence.database import Database
from content_pipeline.infrastructure.persistence.models import ArtifactModel
from content_pipeline.infrastructure.persistence.repositories import (
    ArtifactRepository,
    PipelineConfigRepository,
    RunRepository,
)


@pytest.mark.asyncio
async def test_config_run_ordered_attempts_and_artifacts_survive_sessions(
    tmp_path,
) -> None:
    db = Database(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    await db.create_schema()
    configs = PipelineConfigRepository(db)
    config = await configs.save({"model": "fast"})
    runs = RunRepository(db)
    run = await runs.create_run(1, {"artifact_id": "opaque"}, "manual")
    await runs.save_step_state(run.run_id, "later", {"attempt": 2}, position=2)
    await runs.save_step_state(run.run_id, "first", {"attempt": 1}, position=1)
    await runs.save_step_state(run.run_id, "first", {"attempt": 2}, position=1)
    loaded = await runs.get_run(run.run_id)
    assert (await configs.get_current()).config == config.config
    assert loaded.run_kind == "manual"
    assert [(step.step_id, step.attempt) for step in loaded.steps] == [
        ("first", 1),
        ("first", 2),
        ("later", 2),
    ]
    ref = ArtifactRef(artifact_id="artifact-opaque", media_type="image/png")
    await ArtifactRepository(db).record(run.run_id, ref)
    async with db.session() as session:
        artifact = await session.scalar(select(ArtifactModel))
    assert artifact is not None
    assert (artifact.run_id, artifact.artifact_id, artifact.media_type) == (
        run.run_id,
        "artifact-opaque",
        "image/png",
    )
    serialized = json.dumps(loaded.config_snapshot)
    assert loaded.config_snapshot == {"artifact_id": "opaque"}
    assert str(tmp_path.resolve()) not in serialized
    assert base64.b64encode(b"image bytes").decode() not in serialized
    await db.dispose()


@pytest.mark.asyncio
async def test_failed_run_claim_is_atomic(tmp_path) -> None:
    db = Database(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    await db.create_schema()
    runs = RunRepository(db)
    run = await runs.create_run(1, {}, "full")
    await runs.set_run_status(run.run_id, "failed")

    claims = await asyncio.gather(
        runs.claim_failed_run(run.run_id),
        runs.claim_failed_run(run.run_id),
    )

    assert sorted(claims) == [False, True]
    assert (await runs.get_run(run.run_id)).status == "running"
    await db.dispose()


@pytest.mark.asyncio
async def test_manual_run_state_and_outputs_survive_database_reopen(tmp_path) -> None:
    database_url = f"sqlite+aiosqlite:///{tmp_path / 'manual.db'}"
    database = Database(database_url)
    await database.create_schema()
    runs = RunRepository(database)
    ready = await runs.create_run(
        1,
        {"__execution_mode__": "manual", "steps": {}},
        "full",
        status="ready",
    )
    review = await runs.create_run(
        1,
        {"__execution_mode__": "manual", "steps": {}},
        "full",
        status="ready",
    )
    await runs.save_step_state(
        review.run_id,
        "input",
        {
            "attempt": 1,
            "status": "succeeded",
            "output": {"brief": "approved"},
        },
        position=1,
    )
    await runs.set_run_status(review.run_id, "awaiting_review")
    await database.dispose()

    reopened = Database(database_url)
    await reopened.create_schema()
    reopened_runs = RunRepository(reopened)
    ready_record = await reopened_runs.get_run(ready.run_id)
    review_record = await reopened_runs.get_run(review.run_id)

    assert ready_record.status == "ready"
    assert review_record.status == "awaiting_review"
    assert review_record.steps[0].state["output"] == {"brief": "approved"}
    claims = await asyncio.gather(
        reopened_runs.claim_manual_run(ready.run_id, "ready"),
        reopened_runs.claim_manual_run(ready.run_id, "ready"),
    )
    assert sorted(claims) == [False, True]
    assert (await reopened_runs.get_run(ready.run_id)).status == "running"
    await reopened.dispose()


@pytest.mark.asyncio
async def test_running_attempt_is_marked_interrupted_and_succeeded_is_preserved(
    tmp_path,
) -> None:
    db = Database(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    await db.create_schema()
    runs = RunRepository(db)
    prepared = await runs.create_run(1, {}, "full")
    running = await runs.create_run(1, {}, "full")
    completed = await runs.create_run(1, {}, "full")
    await runs.set_run_status(completed.run_id, "succeeded")
    await runs.save_step_state(
        running.run_id,
        "normalize_brief",
        {"attempt": 1, "status": "running"},
        position=2,
    )
    await runs.save_step_state(
        completed.run_id,
        "input",
        {"attempt": 1, "status": "succeeded"},
        position=1,
    )

    assert await runs.mark_running_interrupted() == 2
    prepared_record = await runs.get_run(prepared.run_id)
    running_record = await runs.get_run(running.run_id)
    completed_record = await runs.get_run(completed.run_id)
    assert prepared_record.status == "interrupted"
    assert prepared_record.steps == []
    assert running_record.status == "interrupted"
    assert running_record.steps[0].state == {
        "attempt": 1,
        "status": "interrupted",
        "error": {
            "code": "interrupted",
            "message": "Run was interrupted by process restart",
        },
    }
    assert completed_record.status == "succeeded"
    assert completed_record.steps[0].state == {
        "attempt": 1,
        "status": "succeeded",
    }
    await db.dispose()
