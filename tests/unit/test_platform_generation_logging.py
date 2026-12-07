import json
import logging
from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any, cast

import pytest
from openai.types.chat import ChatCompletionMessageParam

from content_pipeline.application.steps.implementations import StepImplementations
from content_pipeline.domain.contracts import (
    GeneratePostsInput,
    GeneratePostsOutput,
    OptimizedBrief,
    PostTarget,
)
from content_pipeline.domain.runs import StepContext


def _input() -> GeneratePostsInput:
    return GeneratePostsInput(
        optimized_brief=OptimizedBrief(
            topic="Tea",
            audience="Adults",
            objective="Introduce a product",
            key_message="A refreshing drink",
            visual_direction="Bright",
            constraints=[],
            optimized_brief="A refreshing tea",
        ),
        platforms=[PostTarget(platform="facebook", format="feed", target_chars=1200)],
    )


def _context(max_attempts: int) -> StepContext:
    return StepContext(
        run_id="run-log-test",
        step_id="generate_posts",
        upstream_outputs={},
        config={
            "retry": {"max_attempts": max_attempts, "backoff_s": 0},
            "timeouts": {"text_s": 1},
            "platforms": {
                "facebook": {
                    "copy_config": {
                        "max_chars": 1200,
                        "hashtags": {"min": 2, "max": 5},
                        "cta": True,
                    }
                }
            },
        },
    )


class Text:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = responses
        self.system_messages: list[str] = []

    async def complete(
        self, model_alias: str, messages: Sequence[ChatCompletionMessageParam]
    ) -> Any:
        self.system_messages.append(str(messages[0]))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=json.dumps(response)))
            ]
        )


def _step(text: Text) -> Any:
    return StepImplementations(text, cast(Any, None), cast(Any, None)).executors()[
        "generate_posts"
    ]


@pytest.mark.asyncio
async def test_platform_retry_logs_safe_reason_and_includes_it_in_retry_prompt(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(
        logging.WARNING, logger="content_pipeline.application.steps.implementations"
    )
    text = Text(
        [
            {"caption": "Tea today", "hashtags": ["one"], "cta": "Try it"},
            {"caption": "Tea today", "hashtags": ["one", "two"], "cta": "Try it"},
        ]
    )

    result = await _step(text)(_input(), cast(Any, None), _context(max_attempts=2))

    assert isinstance(result, GeneratePostsOutput)
    assert result.failures == []
    assert len(result.posts) == 1
    assert "hashtag_count_out_of_bounds" in text.system_messages[1]
    assert "trace_id=run-log-test" in caplog.text
    assert "platform=facebook" in caplog.text
    assert "reason=hashtag_count_out_of_bounds" in caplog.text
    assert "retrying=True" in caplog.text


@pytest.mark.asyncio
async def test_platform_final_failure_logs_no_exception_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(
        logging.WARNING, logger="content_pipeline.application.steps.implementations"
    )
    text = Text(
        [
            RuntimeError("private generated content"),
            RuntimeError("private generated content"),
        ]
    )

    result = await _step(text)(_input(), cast(Any, None), _context(max_attempts=2))

    assert isinstance(result, GeneratePostsOutput)
    assert result.failures[0].code == "copy_generation_failed"
    assert "reason=generation_request_failed" in caplog.text
    assert "error_type=RuntimeError" in caplog.text
    assert "private generated content" not in caplog.text
    assert "trace_id=run-log-test" in caplog.text
