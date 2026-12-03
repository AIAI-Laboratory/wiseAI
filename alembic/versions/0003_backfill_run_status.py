from collections import defaultdict

import sqlalchemy as sa

from alembic import op

revision = "0003_backfill_run_status"
down_revision = "0002_run_status"
branch_labels = None
depends_on = None

_RUNS = sa.table(
    "runs",
    sa.column("run_id", sa.String()),
    sa.column("run_kind", sa.String()),
    sa.column("status", sa.String()),
)
_RUN_STEPS = sa.table(
    "run_steps",
    sa.column("run_id", sa.String()),
    sa.column("step_id", sa.String()),
    sa.column("position", sa.Integer()),
    sa.column("attempt", sa.Integer()),
    sa.column("state", sa.JSON()),
)
_PIPELINE_V1 = (
    "input",
    "normalize_brief",
    "optimize_input",
    "generate_image_prompts",
    "generate_image",
)


def upgrade() -> None:
    bind = op.get_bind()
    run_rows = bind.execute(sa.select(_RUNS.c.run_id, _RUNS.c.run_kind)).all()
    step_rows = bind.execute(
        sa.select(
            _RUN_STEPS.c.run_id,
            _RUN_STEPS.c.step_id,
            _RUN_STEPS.c.attempt,
            _RUN_STEPS.c.state,
        ).order_by(
            _RUN_STEPS.c.run_id,
            _RUN_STEPS.c.position,
            _RUN_STEPS.c.attempt,
        )
    ).all()

    latest_by_run: dict[str, dict[str, tuple[int, str]]] = defaultdict(dict)
    for run_id, step_id, attempt, state in step_rows:
        previous = latest_by_run[run_id].get(step_id)
        if previous is None or attempt > previous[0]:
            status = state.get("status") if isinstance(state, dict) else None
            latest_by_run[run_id][step_id] = (
                attempt,
                status if isinstance(status, str) else "unknown",
            )

    for run_id, run_kind in run_rows:
        latest = latest_by_run.get(run_id, {})
        statuses = {state for _, state in latest.values()}
        if "failed" in statuses:
            status = "failed"
        elif "interrupted" in statuses or not latest:
            status = "interrupted"
        elif run_kind == "full" and all(
            latest.get(step_id, (0, ""))[1] == "succeeded" for step_id in _PIPELINE_V1
        ):
            status = "succeeded"
        elif run_kind == "step_test" and len(latest) == 1 and statuses == {"succeeded"}:
            status = "succeeded"
        else:
            status = "interrupted"
        bind.execute(
            sa.update(_RUNS).where(_RUNS.c.run_id == run_id).values(status=status)
        )


def downgrade() -> None:
    """Keep inferred statuses; they remain valid in revision 0002."""
