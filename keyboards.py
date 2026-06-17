"""Инлайн- и реплай-клавиатуры бота."""
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tariffs import TARIFFS
from models_registry import IMAGE_MODELS


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎨 Сгенерировать"), KeyboardButton(text="🧩 Фото с человеком")],
            [KeyboardButton(text="🎬 Видео (Sora)"), KeyboardButton(text="💬 Чат с Grok")],
            [KeyboardButton(text="🧠 Нейросеть"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="💎 Купить генерации"), KeyboardButton(text="👥 Друзья")],
            [KeyboardButton(text="ℹ️ Помощь")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Опишите картинку или нажмите кнопку…",
    )


def tariffs_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for t in TARIFFS.values():
        builder.button(
            text=f"{t.title} — {t.credits}💎 · {t.price_rub}₽/мес",
            callback_data=f"buy:{t.id}",
        )
    builder.adjust(1)
    return builder.as_markup()


def profile_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="💎 Пополнить", callback_data="open_tariffs")
    builder.button(text="👥 Пригласить друга", callback_data="open_referral")
    builder.adjust(1)
    return builder.as_markup()


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]
        ]
    )


def buy_more_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💎 Купить генерации", callback_data="open_tariffs")]
        ]
    )


def models_kb(current: str, auto_prompt: bool = True) -> InlineKeyboardMarkup:
    """Список нейросетей с ценами; галочка у выбранной + тумблер авто-промпта."""
    builder = InlineKeyboardBuilder()
    for m in IMAGE_MODELS.values():
        mark = "✅ " if m.key == current else ""
        builder.button(
            text=f"{mark}{m.title} · {m.cost}💎",
            callback_data=f"setmodel:{m.key}",
        )
    state = "ВКЛ ✅" if auto_prompt else "ВЫКЛ ⬜️"
    builder.button(
        text=f"✨ Авто-промпт (Grok): {state}",
        callback_data="toggle_autoprompt",
    )
    builder.adjust(1)
    return builder.as_markup()


def prompt_review_kb() -> InlineKeyboardMarkup:
    """Кнопки под предложенным промптом."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Создать изображение", callback_data="gen_go")],
            [
                InlineKeyboardButton(text="✏️ Внести правки", callback_data="gen_edit"),
                InlineKeyboardButton(text="🔄 Другой вариант", callback_data="gen_regen"),
            ],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
        ]
    )


def result_kb() -> InlineKeyboardMarkup:
    """Клавиатура под готовой картинкой: начать новый рисунок с нуля."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🆕 Новый рисунок", callback_data="new_image")]
        ]
    )
