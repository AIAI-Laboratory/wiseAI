"""Deterministic, test-only FastAPI app for the Guided Studio preview.

Use ``STUDIO_PREVIEW_FAIL`` anywhere in a submitted brief to make
``normalize_brief`` fail deterministically for the failed-step browser scenario.
"""

import struct
import zlib
from collections.abc import Sequence
from typing import Any

from openai.types.chat import ChatCompletion

from content_pipeline.domain.contracts import ResearchSource
from content_pipeline.main import create_app
from content_pipeline.settings import StudioSettings

_FAILURE_SENTINEL = "STUDIO_PREVIEW_FAIL"


def _tiny_png() -> bytes:
    """Build a valid 1x1 opaque PNG without external fixture files."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return (
            struct.pack(">I", len(data))
            + body
            + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(
            b"IHDR",
            struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0),
        )
        + chunk(b"IDAT", zlib.compress(b"\x00\x30\x68\x88"))
        + chunk(b"IEND", b"")
    )


class _PreviewTextClient:
    async def complete(
        self, model_alias: str, messages: Sequence[Any]
    ) -> ChatCompletion:
        source = str(messages[-1]["content"])
        if _FAILURE_SENTINEL in source:
            raise RuntimeError("Deterministic preview failure requested")
        if "Synthesize the supplied research snippets" in str(messages[0]["content"]):
            content = (
                '{"findings":[{"text":"A deterministic research result",'
                '"source_ids":["preview-source-1"],"inference":false}]}'
            )
        elif "Normalize this brief" in str(messages[0]["content"]):
            content = (
                '{"topic":"Studio preview","audience":"Preview users",'
                '"objective":"Demonstrate the content pipeline",'
                '"key_message":"A deterministic preview of Guided Studio",'
                '"visual_direction":"Clean editorial illustration",'
                '"constraints":[]}'
            )
        else:
            content = '{"prompts":["A simple editorial preview illustration"]}'
        return ChatCompletion.model_validate(
            {
                "id": "studio-preview",
                "object": "chat.completion",
                "created": 0,
                "model": model_alias,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
            }
        )


class _PreviewResearchClient:
    async def search(self, query: str, limit: int) -> Sequence[ResearchSource]:
        return [
            ResearchSource(
                source_id="preview-source-1",
                title="Deterministic preview source",
                url="https://example.test/preview-research",
                excerpt="A deterministic source for preview workflows.",
                retrieved_at="2026-12-05T00:00:00Z",
            )
        ]


class _PreviewImageClient:
    async def generate(
        self, model_alias: str, prompt: str, n: int, size: str
    ) -> Sequence[bytes]:
        del model_alias, prompt, n, size
        return [_tiny_png()]


app = create_app(
    settings=StudioSettings(
        database_url="sqlite+aiosqlite:///./data/studio-preview.db",
        artifact_root="./data/studio-preview-artifacts",
        frontend_origin="http://127.0.0.1:5173",
    ),
    text_client=_PreviewTextClient(),
    image_client=_PreviewImageClient(),
    research_client=_PreviewResearchClient(),
)
