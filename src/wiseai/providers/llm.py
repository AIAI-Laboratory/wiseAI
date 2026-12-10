from typing import cast

import litellm
from litellm.types.utils import ModelResponse

from wiseai.settings import Settings


class LLMClient:
    def __init__(self, settings: Settings):
        self._settings = settings

    async def ask(self, question: str, *, system_prompt: str | None = None) -> str:
        return await self._complete(question, system_prompt=system_prompt)

    async def ask_with_image(
        self,
        question: str,
        image_data_url: str,
        *,
        system_prompt: str | None = None,
    ) -> str:
        """Send an image data URL to the configured model as multimodal input."""
        return await self._complete(
            [
                {"type": "text", "text": question.strip()},
                {"type": "image_url", "image_url": {"url": image_data_url}},
            ],
            system_prompt=system_prompt,
        )

    async def _complete(
        self, content: str | list[dict[str, object]], *, system_prompt: str | None
    ) -> str:
        if not self._settings.llm_api_key:
            raise ValueError("LLM_API_KEY is required")
        if isinstance(content, str):
            content = content.strip()
            if not content:
                raise ValueError("question must not be empty")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": content})

        response = await litellm.acompletion(
            model=self._settings.llm_model,
            messages=messages,
            api_key=self._settings.llm_api_key,
            base_url=self._settings.llm_url_base,
            timeout=self._settings.llm_timeout_seconds,
            stream=False,
        )
        typed_response = cast(ModelResponse, response)
        answer = typed_response.choices[0].message.content
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("LLM returned an empty or non-text response")
        return answer.strip()
