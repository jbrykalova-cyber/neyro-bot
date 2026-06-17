"""Текстовый чат с Grok (xAI) через OpenRouter-эндпоинт ProxyAPI."""
from __future__ import annotations

import asyncio

from openai import OpenAI

import config

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=config.OPENAI_API_KEY,
            base_url=config.OPENROUTER_BASE_URL or None,
        )
    return _client


class ChatError(Exception):
    """Понятная пользователю ошибка чата."""


def _chat_sync(messages: list[dict]) -> str:
    client = _get_client()
    resp = client.chat.completions.create(
        model=config.GROK_MODEL,
        messages=messages,
    )
    return resp.choices[0].message.content or ""


async def chat(messages: list[dict]) -> str:
    try:
        return await asyncio.to_thread(_chat_sync, messages)
    except Exception as exc:  # noqa: BLE001
        raise ChatError(f"Ошибка обращения к Grok: {exc}") from exc
