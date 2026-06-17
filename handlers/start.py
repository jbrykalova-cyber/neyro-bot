"""Команда /start, главное меню, профиль, реферальная система, помощь."""
from aiogram import Router, F
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.types import Message, CallbackQuery

import config
import database as db
import keyboards as kb

router = Router()


WELCOME = (
    "<b>Вжух — и готово!</b> ✨\n\n"
    "Привет! Я — Вжух, твой нейрохудожник. Превращаю слова и фото "
    "в красивые картинки и видео за пару секунд.\n\n"
    "<b>Что умею:</b>\n"
    "• Рисовать картинку по описанию\n"
    "• Редактировать и оживлять твоё фото\n"
    "• Добавлять людей и объекты в кадр\n"
    "• Создавать видео (Sora)\n"
    "• Помогать с идеями в чате (Grok)\n\n"
    "Дарю <b>3 бесплатные генерации на премиум-нейросети</b> (топ-качество) ♥️\n\n"
    "Нажми «Сгенерировать» или просто опиши картинку — и вжух!"
)

HELP = (
    "<b>Как творить вместе со мной</b> ✨\n\n"
    "<b>Картинка по тексту.</b> Опиши, что нарисовать:\n"
    "<i>«рыжий кот в космошлеме, неон, 4k»</i>\n\n"
    "<b>Редактирование фото.</b> Пришли фото с подписью, что изменить:\n"
    "<i>«замени фон на пляж на закате»</i>\n\n"
    "<b>Фото с человеком.</b> Кнопка «Фото с человеком» — добавлю "
    "человека или объект с одного фото на другое.\n\n"
    "<b>Видео.</b> Кнопка «Видео (Sora)» — короткий ролик по описанию.\n\n"
    "<b>Чат с Grok</b> — помогу с идеями, текстами, промптами.\n\n"
    "После любой картинки просто напиши, что поправить — я переделаю это же фото.\n\n"
    "Зови друзей — за каждого дарю бесплатные кристаллы ♥️"
)


@router.message(CommandStart(deep_link=True))
async def start_with_ref(message: Message, command: CommandObject):
    referrer_id = None
    payload = command.args
    if payload and payload.isdigit():
        referrer_id = int(payload)
        if referrer_id == message.from_user.id:
            referrer_id = None

    is_new = await db.get_user(message.from_user.id) is None
    await db.create_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
        referrer_id=referrer_id,
    )

    # Начисляем бонус пригласившему только за нового пользователя
    if is_new and referrer_id:
        referrer = await db.get_user(referrer_id)
        if referrer:
            await db.add_balance(referrer_id, config.REFERRAL_BONUS)
            try:
                await message.bot.send_message(
                    referrer_id,
                    f"🎉 По вашей ссылке пришёл новый друг! "
                    f"Тебе начислено <b>{config.REFERRAL_BONUS}</b>💎.",
                )
            except Exception:
                pass

    await message.answer(
        WELCOME.format(free=config.FREE_GENERATIONS), reply_markup=kb.main_menu()
    )


@router.message(CommandStart())
async def start(message: Message):
    await db.create_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
    )
    await message.answer(
        WELCOME.format(free=config.FREE_GENERATIONS), reply_markup=kb.main_menu()
    )


@router.message(Command("help"))
@router.message(F.text == "ℹ️ Помощь")
async def help_cmd(message: Message):
    await message.answer(HELP, reply_markup=kb.main_menu())


@router.message(Command("profile"))
@router.message(F.text == "👤 Профиль")
async def profile(message: Message):
    user = await db.get_user(message.from_user.id)
    if not user:
        user = await db.create_user(
            message.from_user.id,
            message.from_user.username,
            message.from_user.first_name,
        )
    refs = await db.referral_count(message.from_user.id)
    sub = await db.subscription_info(message.from_user.id)
    if sub["active"]:
        sub_line = (
            f"Подписка активна — осталось <b>{sub['days_left']}</b> дн.\n"
            f"В подписке: <b>{sub['remaining']}</b>💎\n"
        )
    else:
        sub_line = "Подписка не активна — оформи в «Купить генерации»\n"
    available = await db.available_credits(message.from_user.id)
    text = (
        "<b>Твой профиль</b> ✨\n\n"
        f"ID: <code>{user['user_id']}</code>\n"
        f"{sub_line}"
        f"Бонусных кристаллов: <b>{sub['bonus']}</b>💎\n"
        f"Всего создано: <b>{user['total_generated']}</b>\n"
        f"Приглашено друзей: <b>{refs}</b>\n\n"
        f"<b>Доступно сейчас: {available}</b>💎"
    )
    await message.answer(text, reply_markup=kb.profile_kb())


@router.message(Command("referral"))
@router.message(F.text == "👥 Друзья")
async def referral(message: Message):
    await _send_referral(message, message.from_user.id)


@router.callback_query(F.data == "open_referral")
async def referral_cb(call: CallbackQuery):
    await _send_referral(call.message, call.from_user.id)
    await call.answer()


async def _send_referral(message: Message, user_id: int):
    me = await message.bot.get_me()
    link = f"https://t.me/{me.username}?start={user_id}"
    refs = await db.referral_count(user_id)
    text = (
        "<b>Зови друзей — дарю кристаллы</b> ♥️\n\n"
        f"За каждого друга по твоей ссылке дам <b>{config.REFERRAL_BONUS}</b>💎.\n\n"
        f"Твоя ссылка:\n{link}\n\n"
        f"Уже пришло друзей: <b>{refs}</b>"
    )
    await message.answer(text)


@router.message(Command("buy"))
@router.message(F.text == "💎 Купить генерации")
async def buy(message: Message):
    await message.answer(
        "<b>Подписка на 30 дней</b> ✨\n\n"
        "Внутри всё: картинки, редактирование фото, композиция, видео и "
        "безлимитный чат с Grok.\n\n"
        "Расход кристаллов: обычная картинка — 5💎, премиум — 25💎, видео — 60💎. "
        "Чат с Grok — бесплатно.\n\n"
        "Выбери тариф:",
        reply_markup=kb.tariffs_kb(),
    )


@router.callback_query(F.data == "open_tariffs")
async def open_tariffs(call: CallbackQuery):
    await call.message.answer(
        "<b>Выбери тариф подписки:</b>",
        reply_markup=kb.tariffs_kb(),
    )
    await call.answer()
