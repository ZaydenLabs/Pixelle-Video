"""Existing OpenAI-compatible API, including Ollama."""
import asyncio
import json

from openai import AsyncOpenAI

from pixelle_video.utils.llm_util import fetch_available_models
from .base import LLMRequest, ProviderResult, ProbeResult, ProviderError


class OpenAICompatibleProvider:
    capabilities = frozenset({"text", "json", "temperature", "max_tokens", "models"})

    def __init__(self, config):
        self.config = config

    async def probe(self):
        try:
            models = await asyncio.to_thread(fetch_available_models, self.config.api_key, self.config.base_url)
            return ProbeResult(True, f"{len(models)} models")
        except Exception:
            return ProbeResult(False, "API model discovery failed")

    async def generate(self, request: LLMRequest) -> ProviderResult:
        prompt = request.prompt
        if request.schema:
            prompt += "\nReturn only JSON matching this schema:\n" + json.dumps(request.schema, ensure_ascii=False)
        try:
            async with AsyncOpenAI(api_key=self.config.api_key or "dummy-key",
                                   base_url=self.config.base_url or None) as client:
                response = await client.chat.completions.create(
                    model=request.model or "gpt-3.5-turbo",
                    messages=[{"role": "user", "content": prompt}],
                    temperature=request.temperature, max_tokens=request.max_tokens,
                    **request.options,
                )
            usage = response.usage if hasattr(response, "usage") else None
            tokens = {k: getattr(usage, k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                      if type(getattr(usage, k, None)) is int}
            return ProviderResult(response.choices[0].message.content or "", tokens)
        except Exception as exc:
            raise ProviderError(f"API request failed ({type(exc).__name__})") from None
