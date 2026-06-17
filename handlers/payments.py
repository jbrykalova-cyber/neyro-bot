"""Оплата подписки через checkout-страницу ЮKassa (СБП, Т-Банк, карты).

После создания платежа бот сам в фоне ~10 минут проверяет статус и
автоматически активирует подписку. Кнопка «Я оплатил(а)» — как резерв.
"""
from __future__ import annotations

import asyncio

from aiogram import Bot, Router, F
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import config
import database as db
import yookassa_client as yk
from tariffs import get_tariff, Tariff

router = Router()

# Параметры фоновой проверки оплаты
_POLL_EVERY = 15      # секунд между проверками
_POLL_TIMES = 40      # 40 × 15с = 10 минут


async def _credit_and_notify(
    bot: Bot, chat_id: int, user_id: int, tariff: Tariff, payment_id: str
) -> bool:
    """Если платёж зачтён сейчас — шлёт сообщение об успехе. True если начислено."""
    credited = await db.credit_payment(
        user_id, tariff.id, tariff.price_rub, tariff.credits, payment_id
    )
    if credited:
        await bot.send_message(
            chat_id,
            f"Оплата прошла, спасибо! 🫶🏻\n\n"
            f"Подписка <b>{tariff.title}</b> активна на 30 дней.\n"
            f"Доступно <b>{tariff.credits}</b>💎.\n\n"
            f"Поехали творить! ✨",
        )
    return credited


async def _poll_payment(
    bot: Bot, chat_id: int, user_id: int, tariff: Tariff, payment_id: str
):
    """Фоновая задача: ждёт оплату ~10 минут и активирует подписку сама."""
    for _ in range(_POLL_TIMES):
        await asyncio.sleep(_POLL_EVERY)
        try:
            status = await yk.get_status(payment_id)
        except Exception:
            continue
        if status == "succeeded":
            await _credit_and_notify(bot, chat_id, user_id, tariff, payment_id)
            return
        if status == "canceled":
            return


@router.callback_query(F.data.startswith("buy:"))
async def start_payment(call: CallbackQuery):
    tariff_id = call.data.split(":", 1)[1]
    tariff = get_tariff(tariff_id)
    if not tariff:
        await call.answer("Тариф не найден", show_alert=True)
        return
    if not config.YOOKASSA_SECRET_KEY:
        await call.answer("Оплата пока не настроена.", show_alert=True)
        return

    await call.answer("Готовлю оплату…")
    return_url = f"https://t.me/{config.BOT_USERNAME}"
    try:
        payment_id, url = await yk.create_payment(
            tariff.price_rub,
            f"{tariff.title} — подписка Вжух AI",
            return_url,
            metadata={"user_id": call.from_user.id, "tariff_id": tariff.id},
        )
    except Exception:
        await call.message.answer("Не удалось создать оплату, попробуй ещё раз 🙏🏻")
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить", url=url)],
            [InlineKeyboardButton(
                text="✅ Я оплатил(а)",
                callback_data=f"chk:{payment_id}:{tariff.id}",
            )],
        ]
    )
    await call.message.answer(
        f"<b>{tariff.title}</b> — {tariff.price_rub}₽ / 30 дней\n\n"
        "Нажми «💳 Оплатить» — откроется страница ЮKassa со всеми способами: "
        "СБП, Т-Банк, карты.\n\n"
        "Подписка активируется <b>автоматически</b> сразу после оплаты — просто "
        "вернись в бота. Кнопка «✅ Я оплатил(а)» — если хочешь проверить сразу.",
        reply_markup=kb,
    )

    # запускаем фоновую авто-проверку статуса
    asyncio.create_task(
        _poll_payment(
            call.bot, call.message.chat.id, call.from_user.id, tariff, payment_id
        )
    )


@router.callback_query(F.data.startswith("chk:"))
async def check_payment(call: CallbackQuery):
    _, payment_id, tariff_id = call.data.split(":", 2)
    tariff = get_tariff(tariff_id)
    if not tariff:
        await call.answer("Тариф не найден", show_alert=True)
        return

    try:
        status = await yk.get_status(payment_id)
    except Exception:
        await call.answer("Не удалось проверить, попробуй через минуту", show_alert=True)
        return

    if status != "succeeded":
        await call.answer(
            "Оплата ещё не прошла. Если только что оплатил(а) — подожди минуту.",
            show_alert=True,
        )
        return

    credited = await _credit_and_notify(
        call.bot, call.message.chat.id, call.from_user.id, tariff, payment_id
    )
    if credited:
        await call.answer("Готово!")
    else:
        await call.answer("Эта оплата уже зачтена ✅", show_alert=True)
