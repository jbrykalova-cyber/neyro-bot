"""Генерация и редактирование изображений через Google Gemini (Nano Banana).

Модель gemini-2.5-flash-image умеет как генерировать картинку по тексту,
так и редактировать загруженное изображение по текстовой инструкции.
"""
from __future__ import annotations

import asyncio

from google import genai
from google.genai import types

import config

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        http_options = None
        if config.GEMINI_BASE_URL:
            # Работа через прокси-агрегатор (например ProxyAPI) для доступа из РФ
            http_options = types.HttpOptions(base_url=config.GEMINI_BASE_URL)
        _client = genai.Client(
            api_key=config.GEMINI_API_KEY,
            http_options=http_options,
        )
    return _client


class GenerationError(Exception):
    """Понятная пользователю ошибка генерации."""


def _extract_image(response) -> bytes:
    """Достаёт байты картинки из ответа Gemini."""
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        if not content:
            continue
        for part in getattr(content, "parts", []) or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                return inline.data
    # Возможно, сработали фильтры безопасности
    raise GenerationError(
        "Модель не вернула изображение. Попробуйте переформулировать запрос "
        "— возможно, он нарушает правила безопасности."
    )


def _generate_sync(
    prompt: str, image_bytes: bytes | None, mime: str, model: str
) -> bytes:
    client = _get_client()
    parts: list = [prompt]
    if image_bytes is not None:
        parts.append(types.Part.from_bytes(data=image_bytes, mime_type=mime))
    response = client.models.generate_content(model=model, contents=parts)
    return _extract_image(response)


async def generate_image(
    prompt: str,
    image_bytes: bytes | None = None,
    mime: str = "image/jpeg",
    model: str | None = None,
) -> bytes:
    """Асинхронная обёртка. Возвращает PNG/JPEG байты картинки.

    Если передан image_bytes — это режим редактирования (image+text),
    иначе генерация по тексту. model — ID модели Gemini (по умолчанию из конфига).
    """
    model = model or config.GEMINI_MODEL
    try:
        return await asyncio.to_thread(
            _generate_sync, prompt, image_bytes, mime, model
        )
    except GenerationError:
        raise
    except Exception as exc:  # noqa: BLE001 — показываем человеку обобщённо
        raise GenerationError(f"Ошибка обращения к нейросети: {exc}") from exc


def _generate_multi_sync(
    prompt: str, images: list[bytes], mime: str, model: str
) -> bytes:
    client = _get_client()
    parts: list = [prompt]
    for img in images:
        parts.append(types.Part.from_bytes(data=img, mime_type=mime))
    response = client.models.generate_content(model=model, contents=parts)
    return _extract_image(response)


async def generate_with_images(
    prompt: str,
    images: list[bytes],
    mime: str = "image/jpeg",
    model: str | None = None,
) -> bytes:
    """Композиция/редактирование на основе НЕСКОЛЬКИХ изображений.

    Например: первое фото — сцена/фон, второе — человек/объект, который нужно
    органично добавить в первое.
    """
    model = model or config.GEMINI_MODEL
    try:
        return await asyncio.to_thread(
            _generate_multi_sync, prompt, images, mime, model
        )
    except GenerationError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise GenerationError(f"Ошибка обращения к нейросети: {exc}") from exc
