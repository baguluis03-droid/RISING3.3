"""Optional external AI generation helpers used by composed backend routers.

Keeping provider setup and response parsing here prevents ``server.py`` from
becoming a business-logic container again. Every helper degrades safely when
the optional integration package or API key is unavailable.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional
import uuid

try:
    from emergentintegrations.llm.chat import LlmChat, UserMessage
except Exception:
    LlmChat = None
    UserMessage = None


logger = logging.getLogger(__name__)


def _api_key() -> str:
    return str(os.environ.get("EMERGENT_LLM_KEY") or "")


async def ai_text(system: str, prompt: str, session_id: Optional[str] = None) -> str:
    """Generate one text response with the configured low-cost model."""
    api_key = _api_key()
    if not api_key or LlmChat is None or UserMessage is None:
        return ""
    try:
        session = session_id or str(uuid.uuid4())
        chat = LlmChat(
            api_key=api_key,
            session_id=session,
            system_message=system,
        ).with_model("anthropic", "claude-haiku-4-5-20251001")
        result = await chat.send_message(UserMessage(text=prompt))
        return (result or "").strip()
    except Exception as exc:
        logger.warning("AI text failed: %s", exc)
        return ""


async def ai_json(system: str, prompt: str) -> Any:
    """Generate JSON and safely strip optional markdown fences."""
    raw = await ai_text(
        system + " Responda APENAS com JSON válido, sem cercas de markdown.",
        prompt,
    )
    if not raw:
        return None
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()
    try:
        return json.loads(raw)
    except Exception as exc:
        logger.warning("JSON parse fail: %s raw=%s", exc, raw[:200])
        return None


async def ai_generate_cover(prompt: str) -> Optional[str]:
    """Generate a square cover and return its raw base64 payload."""
    api_key = _api_key()
    if not api_key or LlmChat is None or UserMessage is None:
        return None
    try:
        chat = LlmChat(
            api_key=api_key,
            session_id=str(uuid.uuid4()),
            system_message="You generate vibrant, professional music album covers.",
        ).with_model(
            "gemini", "gemini-3.1-flash-image-preview"
        ).with_params(modalities=["image", "text"])
        message = UserMessage(
            text=(
                "Album cover art square 1:1, no text, premium music industry "
                f"aesthetic, vibrant. Concept: {prompt}"
            )
        )
        _, images = await chat.send_message_multimodal_response(message)
        if images:
            return images[0]["data"]
    except Exception as exc:
        logger.warning("Cover gen failed: %s", exc)
    return None


__all__ = ["ai_generate_cover", "ai_json", "ai_text"]
