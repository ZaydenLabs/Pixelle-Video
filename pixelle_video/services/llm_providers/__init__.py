from .base import LLMProvider, UnsupportedCapability, current_config, provider_scope


def resolve_provider(config) -> LLMProvider:
    if config.provider == "api":
        from .openai_compatible import OpenAICompatibleProvider
        return OpenAICompatibleProvider(config)
    if config.provider == "codex":
        from .codex import CodexProvider
        return CodexProvider(config)
    if config.provider == "copilot":
        from .copilot import CopilotProvider
        return CopilotProvider(config)
    if config.provider == "antigravity":
        from .antigravity import AntigravityProvider
        return AntigravityProvider(config)
    raise UnsupportedCapability("Unsupported LLM provider")


__all__ = ["resolve_provider", "current_config", "provider_scope"]
