"""Админ-панель: статистика, начисление генераций, рассылка, бан."""
import asyncio

from aiogram import Router, F
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

import config
import database as db

router = Router()


def _is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS


@router.message(Command("admin"))
async def admin_help(message: Message):
    if not _is_admin(message.from_user.id):
        return
    await message.answer(
        "🛠 <b>Админ-панель</b>\n\n"
        "/stats — статистика\n"
        "/give &lt;user_id&gt; &lt;кол-во&gt; — начислить генерации\n"
        "/ban &lt;user_id&gt; — заблокировать\n"
        "/unban &lt;user_id&gt; — разблокировать\n"
        "/broadcast &lt;текст&gt; — рассылка всем пользователям"
    )


@router.message(Command("stats"))
async def stats(message: Message):
    if not _is_admin(message.from_user.id):
        return
    s = await db.stats()
    await message.answer(
        "📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: <b>{s['users']}</b> (+{s['new_today']} за сутки)\n"
        f"🎨 Генераций всего: <b>{s['generations']}</b>\n"
        f"💳 Оплат: <b>{s['payments']}</b>\n"
        f"💰 Выручка: <b>{s['revenue']} ₽</b>"
    )


@router.message(Command("give"))
async def give(message: Message, command: CommandObject):
    if not _is_admin(message.from_user.id):
        return
    args = (command.args or "").split()
    if len(args) != 2 or not args[0].isdigit() or not args[1].lstrip("-").isdigit():
        await message.answer("Использование: /give &lt;user_id&gt; &lt;кол-во&gt;")
        return
    user_id, amount = int(args[0]), int(args[1])
    if not await db.get_user(user_id):
        await message.answer("Пользователь не найден.")
        return
    await db.add_balance(user_id, amount)
    await message.answer(f"Начислено {amount}💎 пользователю {user_id}.")
    try:
        await message.bot.send_message(
            user_id, f"Тебе начислено <b>{amount}</b>💎 ♥️"
        )
    except Exception:
        pass


@router.message(Command("ban"))
async def ban(message: Message, command: CommandObject):
    if not _is_admin(message.from_user.id):
        return
    if not command.args or not command.args.strip().isdigit():
        await message.answer("Использование: /ban &lt;user_id&gt;")
        return
    await db.set_banned(int(command.args.strip()), True)
    await message.answer("🚫 Пользователь заблокирован.")


@router.message(Command("unban"))
async def unban(message: Message, command: CommandObject):
    if not _is_admin(message.from_user.id):
        return
    if not command.args or not command.args.strip().isdigit():
        await message.answer("Использование: /unban &lt;user_id&gt;")
        return
    await db.set_banned(int(command.args.strip()), False)
    await message.answer("✅ Пользователь разблокирован.")


@router.message(Command("broadcast"))
async def broadcast(message: Message, command: CommandObject):
    if not _is_admin(message.from_user.id):
        return
    text = command.args
    if not text:
        await message.answer("Использование: /broadcast &lt;текст сообщения&gt;")
        return
    user_ids = await db.all_user_ids()
    await message.answer(f"📤 Начинаю рассылку для {len(user_ids)} пользователей…")
    sent, failed = 0, 0
    for uid in user_ids:
        try:
            await message.bot.send_message(uid, text)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)  # ~20 сообщений/сек, бережём лимиты Telegram
    await message.answer(f"✅ Готово. Отправлено: {sent}, ошибок: {failed}.")
