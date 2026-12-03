from collections.abc import Sequence

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion, ChatCompletionMessageParam

from content_pipeline.settings import Settings


class LiteLLMProxyClient:
    def __init__(self, client: AsyncOpenAI) -> None:
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> "LiteLLMProxyClient":
        api_key = settings.proxy_api_key.strip()
        if not api_key:
            raise ValueError("LiteLLM Proxy API key must be configured")

        return cls(
            AsyncOpenAI(
                base_url=settings.proxy_url,
                api_key=api_key,
            )
        )

    async def check_proxy(self) -> None:
        await self._client.models.list()

    async def complete(
        self,
        model_alias: str,
        messages: Sequence[ChatCompletionMessageParam],
    ) -> ChatCompletion:
        return await self._client.chat.completions.create(
            model=model_alias,
            messages=messages,
            response_format={"type": "json_object"},
        )

    async def chat(
        self, model_alias: str, messages: Sequence[ChatCompletionMessageParam]
    ) -> ChatCompletion:
        return await self._client.chat.completions.create(
            model=model_alias, messages=messages
        )
