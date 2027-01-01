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

"""
FastAPI Dependencies

Provides dependency injection for PixelleVideoCore and other services.
"""

from typing import Annotated
from fastapi import Depends, Request, HTTPException
from pixelle_video.services.llm_providers import provider_scope
from loguru import logger

from pixelle_video.service import PixelleVideoCore


# Global Pixelle-Video instance
_pixelle_video_instance: PixelleVideoCore = None


async def get_pixelle_video() -> PixelleVideoCore:
    """
    Get Pixelle-Video core instance (dependency injection)
    
    Returns:
        PixelleVideoCore instance
    """
    global _pixelle_video_instance
    
    if _pixelle_video_instance is None:
        _pixelle_video_instance = PixelleVideoCore()
        await _pixelle_video_instance.initialize()
        logger.info("✅ Pixelle-Video initialized for API")
    
    return _pixelle_video_instance


async def shutdown_pixelle_video():
    """Shutdown Pixelle-Video instance and cleanup resources"""
    global _pixelle_video_instance
    if _pixelle_video_instance:
        logger.info("Shutting down Pixelle-Video...")
        await _pixelle_video_instance.cleanup()
        _pixelle_video_instance = None
    
    from pixelle_video.services.frame_html import HTMLFrameGenerator
    await HTMLFrameGenerator.close_browser()


def provider_http_error(error):
    from pixelle_video.services.llm_providers.base import (
        AuthenticationError, InvalidResponse, ProviderTimeout, QuotaExceeded,
        Unavailable, UnsupportedCapability,
    )

    statuses = {AuthenticationError: 503, Unavailable: 503, ProviderTimeout: 504,
                QuotaExceeded: 429, UnsupportedCapability: 422, InvalidResponse: 502}
    return HTTPException(status_code=statuses.get(type(error), 502), detail=str(error))


async def request_core(request: Request):
    with provider_scope() as cfg:
        if cfg.provider in {"codex", "copilot", "antigravity"}:
            if (not request.client or request.client.host not in {"127.0.0.1", "::1"}
                    or request.url.hostname not in {"127.0.0.1", "localhost", "::1"}
                    or any(h in request.headers for h in ("origin", "forwarded", "x-forwarded-for"))):
                name = {"codex": "Codex", "copilot": "GitHub Copilot CLI", "antigravity": "Antigravity CLI"}[cfg.provider]
                raise HTTPException(403, f"{name} requires a local client")
        yield await get_pixelle_video()


# Type alias for dependency injection
PixelleVideoDep = Annotated[PixelleVideoCore, Depends(request_core)]

