"""ЮKassa API: создание платежа (checkout-ссылка) и проверка статуса.

Через API-протокол на странице оплаты автоматически показываются все
включённые способы: СБП, Т-Банк, банковские карты и др.
"""
from __future__ import annotations

import uuid

import aiohttp

import config

API = "https://api.yookassa.ru/v3/payments"


class YooKassaError(Exception):
    pass


def _auth() -> aiohttp.BasicAuth:
    return aiohttp.BasicAuth(config.YOOKASSA_SHOP_ID, config.YOOKASSA_SECRET_KEY)


async def create_payment(
    amount_rub: int, description: str, return_url: str, metadata: dict | None = None
) -> tuple[str, str]:
    """Создаёт платёж. Возвращает (payment_id, confirmation_url)."""
    body = {
        "amount": {"value": f"{amount_rub}.00", "currency": "RUB"},
        "confirmation": {"type": "redirect", "return_url": return_url},
        "capture": True,
        "description": description[:128],
    }
    if metadata:
        body["metadata"] = metadata
    headers = {
        "Idempotence-Key": str(uuid.uuid4()),
        "Content-Type": "application/json",
    }
    async with aiohttp.ClientSession() as s:
        async with s.post(API, json=body, headers=headers, auth=_auth()) as r:
            d = await r.json()
    if d.get("type") == "error":
        raise YooKassaError(d.get("description", "ошибка ЮKassa"))
    return d["id"], d["confirmation"]["confirmation_url"]


async def get_status(payment_id: str) -> str:
    """Возвращает статус: 'pending' | 'succeeded' | 'canceled' | 'waiting_for_capture'."""
    async with aiohttp.ClientSession() as s:
        async with s.get(f"{API}/{payment_id}", auth=_auth()) as r:
            d = await r.json()
    if d.get("type") == "error":
        raise YooKassaError(d.get("description", "ошибка ЮKassa"))
    return d.get("status", "pending")
