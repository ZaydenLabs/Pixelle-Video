"""Transport-independent LLM contracts. Never include input or diagnostics in errors."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Protocol

from pixelle_video.config import config_manager
from pixelle_video.config.schema import LLMConfig


class ProviderError(RuntimeError):
    pass


class Unavailable(ProviderError):
    pass


class UnsupportedCapability(ProviderError):
    pass


class AuthenticationError(ProviderError):
    pass


class QuotaExceeded(ProviderError):
    pass


class InvalidResponse(ProviderError):
    pass


class ProviderTimeout(ProviderError):
    pass


@dataclass(frozen=True)
class LLMRequest:
    prompt: str = field(repr=False)
    model: str
    temperature: float
    max_tokens: int
    schema: dict | None = None
    options: dict = field(default_factory=dict, repr=False)
    operation: str = "text"


@dataclass(frozen=True)
class ProviderResult:
    text: str = field(repr=False)
    usage: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ProbeResult:
    available: bool
    detail: str


class LLMProvider(Protocol):
    capabilities: frozenset[str]

    async def probe(self) -> ProbeResult: ...
    async def generate(self, request: LLMRequest) -> ProviderResult: ...


_job: ContextVar[LLMConfig | None] = ContextVar("pixelle_llm", default=None)


def current_config() -> LLMConfig:
    return _job.get() or config_manager.config.llm


@contextmanager
def provider_scope():
    """Nested calls and asyncio tasks inherit their submitting job's choice."""
    token = _job.set(current_config().model_copy())
    try:
        yield current_config()
    finally:
        _job.reset(token)
