"""Генерация и редактирование изображений через OpenAI GPT Image (ChatGPT).

Используется тот же клиент OpenAI/ProxyAPI, что и для Sora.
"""
from __future__ import annotations

import asyncio
import base64

from openai import OpenAI

import config

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=config.OPENAI_API_KEY,
            base_url=config.OPENAI_BASE_URL or None,
        )
    return _client


class GenerationError(Exception):
    """Понятная пользователю ошибка генерации."""


def _b64_from_response(resp) -> bytes:
    data = getattr(resp, "data", None) or []
    if not data or not getattr(data[0], "b64_json", None):
        raise GenerationError(
            "Модель не вернула изображение. Возможно, запрос нарушает правила "
            "безопасности — попробуйте переформулировать."
        )
    return base64.b64decode(data[0].b64_json)


def _generate_sync(prompt: str, model: str, size: str, quality: str | None) -> bytes:
    client = _get_client()
    kwargs = {"model": model, "prompt": prompt, "size": size, "n": 1,
              "moderation": "low"}
    if quality:
        kwargs["quality"] = quality
    resp = client.images.generate(**kwargs)
    return _b64_from_response(resp)


def _edit_sync(
    prompt: str, images: list[bytes], model: str, size: str, quality: str | None
) -> bytes:
    client = _get_client()
    files = [(f"image_{i}.png", img, "image/png") for i, img in enumerate(images)]
    image_arg = files if len(files) > 1 else files[0]
    kwargs = {"model": model, "image": image_arg, "prompt": prompt, "size": size,
              "n": 1, "extra_body": {"moderation": "low"}}
    if quality:
        kwargs["quality"] = quality
    resp = client.images.edit(**kwargs)
    return _b64_from_response(resp)


async def generate_image(
    prompt: str,
    images: list[bytes] | None = None,
    model: str = "gpt-image-1",
    size: str | None = None,
    quality: str | None = None,
) -> bytes:
    """Текст→картинка (images=None) или редактирование/композиция (images задан)."""
    size = size or "1024x1024"
    try:
        if images:
            return await asyncio.to_thread(
                _edit_sync, prompt, images, model, size, quality
            )
        return await asyncio.to_thread(_generate_sync, prompt, model, size, quality)
    except GenerationError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise GenerationError(f"Ошибка обращения к нейросети: {exc}") from exc
