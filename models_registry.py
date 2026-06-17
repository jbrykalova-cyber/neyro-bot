"""Реестр нейросетей для генерации изображений — выбор пользователя + цена.

Цена указана в «генерациях» (внутренняя валюта бота). Чем дороже/качественнее
модель, тем больше списывается. Реальные ID моделей доступны через ProxyAPI.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ImageModel:
    key: str               # внутренний ключ
    title: str             # как показываем пользователю
    provider: str          # 'google' | 'openai'
    model_id: str          # реальный ID модели в API
    cost: int              # стоимость в генерациях
    quality: str | None = None  # для OpenAI: 'high'/'medium'/'low'
    size: str | None = None     # для OpenAI: напр. '1024x1536'


# Порядок = порядок кнопок в меню выбора
IMAGE_MODELS: dict[str, ImageModel] = {
    "nano2": ImageModel(
        "nano2", "🍌 Стандарт (Nano Banana)", "google",
        "gemini-2.5-flash-image", 5,
    ),
    "pro": ImageModel(
        "pro", "🌟 Pro (Nano Banana Pro)", "google",
        "gemini-3-pro-image-preview", 15,
    ),
    "gptpro": ImageModel(
        "gptpro", "💎 Премиум (GPT Image 2, HQ)", "openai",
        "gpt-image-2", 25, quality="high", size="1024x1536",
    ),
}

DEFAULT_MODEL = "nano2"


def get_model(key: str | None) -> ImageModel:
    return IMAGE_MODELS.get(key or DEFAULT_MODEL, IMAGE_MODELS[DEFAULT_MODEL])
