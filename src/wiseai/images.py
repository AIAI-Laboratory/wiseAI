from dataclasses import dataclass

import litellm

from wiseai.settings import Settings


@dataclass(frozen=True, slots=True)
class GeneratedImage:
    url: str | None
    b64_json: str | None
    revised_prompt: str | None


class ImageGenerator:
    def __init__(self, settings: Settings):
        self._settings = settings

    async def generate(self, prompt: str) -> GeneratedImage:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("prompt must not be empty")
        api_key = self._settings.image_api_key or self._settings.llm_api_key
        if not api_key:
            raise ValueError("IMAGE_API_KEY or LLM_API_KEY is required")

        response = await litellm.aimage_generation(
            model=self._settings.image_model,
            prompt=prompt,
            api_key=api_key,
            api_base=self._settings.image_url_base,
            n=1,
            size=self._settings.image_size,
            timeout=self._settings.image_timeout_seconds,
        )
        if not response.data:
            raise RuntimeError("Image provider returned no images")

        image = response.data[0]
        if not image.url and not image.b64_json:
            raise RuntimeError("Image provider returned neither a URL nor image data")
        return GeneratedImage(
            url=image.url,
            b64_json=image.b64_json,
            revised_prompt=image.revised_prompt,
        )
