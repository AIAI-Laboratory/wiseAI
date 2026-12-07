import json
from collections.abc import Sequence
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from openai.types.chat import ChatCompletionMessageParam

from content_pipeline.application.steps.implementations import StepImplementations
from content_pipeline.domain.contracts import InputBrief, ResearchOutput, ResearchSource
from content_pipeline.domain.runs import StepContext


@pytest.mark.asyncio
async def test_inference_with_model_citations_is_not_emitted_as_cited_fact() -> None:
    source = ResearchSource(
        source_id="exa-1",
        title="Source",
        url="https://example.test/source",
        excerpt="Research excerpt",
        retrieved_at=datetime(2026, 12, 5, tzinfo=UTC),
    )

    class Search:
        async def search(self, query: str, limit: int) -> list[ResearchSource]:
            return [source]

    class Text:
        async def complete(
            self, model_alias: str, messages: Sequence[ChatCompletionMessageParam]
        ) -> Any:
            response = {
                "findings": [
                    {
                        "text": "Reasoned implication",
                        "source_ids": [source.source_id],
                        "inference": True,
                    }
                ]
            }
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=json.dumps(response))
                    )
                ]
            )

    implementations = StepImplementations(
        Text(), cast(Any, None), cast(Any, None), Search()
    )
    context = StepContext(
        run_id="run-1",
        step_id="research_web",
        upstream_outputs={},
        config={},
    )
    result = await implementations.executors()["research_web"](
        InputBrief(brief="An idea"), cast(Any, None), context
    )

    assert isinstance(result, ResearchOutput)
    assert result.summary == "Inference: Reasoned implication"
    assert result.sources == [source]
