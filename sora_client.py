"""Генерация видео через Sora 2 (OpenAI API, в т.ч. через ProxyAPI).

Видео генерируется асинхронно: задание ставится в очередь, опрашивается до
готовности, затем скачивается MP4. SDK openai делает это через create_and_poll.
"""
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
            base_url=config.OPENAI_BASE_URL or None,
        )
    return _client


class VideoError(Exception):
    """Понятная пользователю ошибка генерации видео."""


def _generate_sync(prompt: str, seconds: str, size: str) -> bytes:
    client = _get_client()
    video = client.videos.create_and_poll(
        model=config.SORA_MODEL,
        prompt=prompt,
        seconds=seconds,
        size=size,
        poll_interval_ms=5000,
    )
    if video.status != "completed":
        err = getattr(video, "error", None)
        msg = getattr(err, "message", None) if err else None
        raise VideoError(
            msg
            or "Видео не сгенерировано. Возможно, запрос нарушает правила "
            "безопасности (например, реальные люди) — попробуйте переформулировать."
        )
    content = client.videos.download_content(video.id, variant="video")
    return content.read()


async def generate_video(
    prompt: str,
    seconds: str = "4",
    size: str = "720x1280",
) -> bytes:
    """Возвращает байты MP4. seconds: '4'|'8'|'12', size: напр. '720x1280'."""
    try:
        return await asyncio.to_thread(_generate_sync, prompt, seconds, size)
    except VideoError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise VideoError(f"Ошибка обращения к Sora: {exc}") from exc
