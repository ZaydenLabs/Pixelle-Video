# Copyright (C) 2025 AIDC-AI
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#     http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Public text facade shared by pipelines, WebUI and REST."""
import json
import re
import time
from collections import Counter
from typing import Type, TypeVar

from loguru import logger
from pydantic import BaseModel

from .llm_providers import resolve_provider, current_config
from .llm_providers.base import InvalidResponse, LLMRequest, UnsupportedCapability

T = TypeVar("T", bound=BaseModel)


class LLMService:
    def __init__(self, config: dict):
        self.invocations = Counter()
        self.token_usage = Counter()

    @property
    def active(self):
        return current_config().active_model

    @property
    def capabilities(self):
        return resolve_provider(current_config()).capabilities

    async def probe(self):
        return await resolve_provider(current_config()).probe()

    async def __call__(self, prompt: str, api_key: str | None = None,
                       base_url: str | None = None, model: str | None = None,
                       temperature: float = 0.7, max_tokens: int = 2000,
                       response_type: type[T] | None = None, *,
                       json_schema: dict | None = None, operation: str = "text",
                       **kwargs) -> str | T:
        cfg = current_config().model_copy()
        if not isinstance(prompt, str) or kwargs.get("stream") or "images" in kwargs:
            raise UnsupportedCapability("Expected a non-streaming text request")
        agent = cfg.provider != "api"
        if agent:
            provider_name = {"codex": "Codex CLI", "copilot": "GitHub Copilot CLI",
                             "antigravity": "Antigravity CLI"}[cfg.provider]
            if api_key is not None or base_url is not None or kwargs:
                raise UnsupportedCapability(f"{provider_name} does not support API overrides or extra arguments")
            model = model or (cfg.agent_model if cfg.provider == "codex" else getattr(cfg, cfg.provider + "_model"))
        else:
            cfg.api_key = api_key or cfg.api_key
            cfg.base_url = base_url or cfg.base_url
            model = model or cfg.model
        schema = response_type.model_json_schema() if response_type else json_schema
        provider = resolve_provider(cfg)
        request = LLMRequest(prompt, model, temperature, max_tokens, schema, kwargs, operation)
        start = time.monotonic()
        self.invocations[cfg.provider] += 1
        call_number = self.invocations[cfg.provider]
        success = False
        usage = {}
        try:
            result = await provider.generate(request)
            usage = result.usage
            self.token_usage.update({(cfg.provider, k): v for k, v in usage.items()})
            content = result.text
            if not isinstance(content, str) or not content.strip():
                raise InvalidResponse("Empty LLM output")
            if schema and agent:
                try:
                    data = json.loads(content)
                    if response_type:
                        content = response_type.model_validate(data, strict=True)
                    else:
                        if not isinstance(data, dict) or set(data) != set(schema["properties"]):
                            raise InvalidResponse("Unexpected scene fields")
                        for key, spec in schema["properties"].items():
                            values = data[key]
                            if (not isinstance(values, list) or len(values) != spec["minItems"]
                                    or any(not isinstance(v, str) or not v.strip() for v in values)):
                                raise InvalidResponse("Invalid scene list")
                except (ValueError, KeyError, TypeError):
                    raise InvalidResponse("Invalid structured CLI response") from None
            elif response_type:
                try:
                    content = self._parse_response_as_model(content, response_type)
                except ValueError:
                    raise InvalidResponse("Invalid structured API response") from None
            success = True
            return content
        finally:
            logger.info("LLM provider={} call={} duration={:.2f}s success={} usage={}",
                        cfg.provider, call_number, time.monotonic() - start, success, usage)

    def _parse_response_as_model(self, content: str, response_type: Type[T]) -> T:
        """
        Parse LLM response content as Pydantic model
        
        Args:
            content: Raw LLM response text
            response_type: Target Pydantic model class
        
        Returns:
            Parsed model instance
        """
        # Try direct JSON parsing first
        try:
            data = json.loads(content)
            return response_type.model_validate(data)
        except json.JSONDecodeError:
            pass
        
        # Try extracting from markdown code block
        json_pattern = r'```(?:json)?\s*([\s\S]+?)\s*```'
        match = re.search(json_pattern, content, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(1))
                return response_type.model_validate(data)
            except json.JSONDecodeError:
                pass
        
        # Try to find any JSON object in the text
        brace_start = content.find('{')
        brace_end = content.rfind('}')
        if brace_start != -1 and brace_end > brace_start:
            try:
                json_str = content[brace_start:brace_end + 1]
                data = json.loads(json_str)
                return response_type.model_validate(data)
            except json.JSONDecodeError:
                pass
        
        raise InvalidResponse("Expected JSON object")
