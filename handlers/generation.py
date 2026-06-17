"""Основная логика: генерация и редактирование изображений."""
from __future__ import annotations

import io

from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, BufferedInputFile

import config
import database as db
import keyboards as kb
from gemini_client import generate_image, generate_with_images, GenerationError
import gpt_image_client
import grok_client
from sora_client import generate_video, VideoError
from models_registry import get_model

router = Router()

# Тексты кнопок главного меню — их не считаем промптами
MENU_TEXTS = {
    "🎨 Сгенерировать",
    "🧩 Фото с человеком",
    "🎬 Видео (Sora)",
    "💬 Чат с Grok",
    "🧠 Нейросеть",
    "👤 Профиль",
    "💎 Купить генерации",
    "👥 Друзья",
    "ℹ️ Помощь",
}


class Gen(StatesGroup):
    waiting_prompt = State()        # ждём текстовое описание
    waiting_edit_caption = State()  # прислали фото, ждём инструкцию


class Combine(StatesGroup):
    wait_base = State()    # ждём основное фото (сцена/фон)
    wait_person = State()  # ждём фото человека/объекта
    wait_prompt = State()  # ждём инструкцию


class Video(StatesGroup):
    wait_prompt = State()  # ждём описание видео


class Chat(StatesGroup):
    active = State()  # активный диалог с Grok


class PromptReview(StatesGroup):
    review = State()  # показан предложенный промпт, ждём решение/правку


async def _grok_make_prompt(
    idea: str,
    current: str | None = None,
    correction: str | None = None,
    edit: bool = False,
) -> str:
    """Просит Grok составить/доработать промпт.

    edit=False — детальный промпт для генерации с нуля.
    edit=True — короткая инструкция для редактирования существующего фото
    (без описания всей сцены, только что изменить).
    """
    if edit:
        system = {
            "role": "system",
            "content": (
                "Ты помогаешь сформулировать инструкцию для редактирования "
                "ФОТО. По пожеланию пользователя составь ОДНУ чёткую короткую "
                "инструкцию на русском — что именно изменить на фото. "
                "Не описывай всю сцену заново, опиши только нужные изменения. "
                "Не упоминай сохранение лица/ракурса — это добавится отдельно. "
                "Верни только текст инструкции, до ~40 слов."
            ),
        }
    else:
        system = {
            "role": "system",
            "content": (
                "Ты — эксперт по промптам для генерации изображений. "
                "Составь ОДИН подробный промпт на русском: опиши объект, стиль, "
                "композицию, освещение, ракурс, фон, детализацию и качество "
                "(например «фотореализм, 4k, мягкий студийный свет»). "
                "Без вступлений и пояснений — верни только текст промпта, до ~80 слов."
            ),
        }
    if correction and current:
        user = {
            "role": "user",
            "content": f"Текущий промпт: {current}\n"
            f"Правка пользователя: {correction}\n"
            "Перепиши промпт с учётом правки.",
        }
    elif current:
        user = {
            "role": "user",
            "content": f"Идея: {idea}\nДай ДРУГОЙ вариант промпта, отличный от: {current}",
        }
    else:
        user = {"role": "user", "content": f"Идея пользователя: {idea}"}
    return (await grok_client.chat([system, user])).strip()


# История чата с Grok по пользователю (в памяти процесса)
_chat_history: dict[int, list[dict]] = {}
_CHAT_HISTORY_LIMIT = 20


# «Нить диалога» по картинке: для каждого пользователя храним последний
# результат и историю инструкций, чтобы правки накладывались друг на друга.
# Ключ — user_id. Хранится в памяти процесса (одна копия бота).
_session_image: dict[int, bytes] = {}
_session_history: dict[int, list[str]] = {}
# Сколько последних инструкций передавать модели как контекст
_HISTORY_LIMIT = 6


def _reset_session(user_id: int) -> None:
    _session_image.pop(user_id, None)
    _session_history.pop(user_id, None)


@router.message(F.text == "🎨 Сгенерировать")
async def ask_prompt(message: Message, state: FSMContext):
    await state.set_state(Gen.waiting_prompt)
    _reset_session(message.from_user.id)  # начинаем новую нить
    await message.answer(
        "Опиши, что нарисовать — и вжух! ✨\n\n"
        "Например: <i>«киберпанк-город ночью, дождь, неоновые вывески»</i>\n\n"
        "Или пришли фото с подписью, чтобы я его отредактировал.",
        reply_markup=kb.cancel_kb(),
    )


@router.callback_query(F.data == "cancel")
async def cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.answer("Окей, отменил. Ты в главном меню.", reply_markup=kb.main_menu())
    await call.answer()


# ---------- Выбор нейросети ----------

@router.message(F.text == "🧠 Нейросеть")
async def choose_model(message: Message):
    uid = message.from_user.id
    current = await db.get_image_model(uid)
    auto = await db.get_auto_prompt(uid)
    m = get_model(current)
    await message.answer(
        "<b>Выбор нейросети для картинок</b> ✨\n\n"
        f"Сейчас выбрана: <b>{m.title}</b> ({m.cost}💎 за генерацию)\n\n"
        "Чем мощнее модель — тем дороже. Выбор применяется к генерации, "
        "редактированию и композиции фото.\n\n"
        "<b>Авто-промпт</b>: Grok улучшает твой запрос перед генерацией "
        "и показывает на проверку — повышает качество.",
        reply_markup=kb.models_kb(current, auto),
    )


@router.callback_query(F.data.startswith("setmodel:"))
async def set_model(call: CallbackQuery):
    key = call.data.split(":", 1)[1]
    m = get_model(key)
    await db.set_image_model(call.from_user.id, m.key)
    auto = await db.get_auto_prompt(call.from_user.id)
    await call.message.edit_text(
        f"Выбрана нейросеть: <b>{m.title}</b>\n"
        f"Стоимость генерации: <b>{m.cost}</b>💎\n\n"
        "Теперь просто пришли описание или фото ✨",
        reply_markup=kb.models_kb(m.key, auto),
    )
    await call.answer("Нейросеть изменена")


@router.callback_query(F.data == "toggle_autoprompt")
async def toggle_autoprompt(call: CallbackQuery):
    uid = call.from_user.id
    new_val = not await db.get_auto_prompt(uid)
    await db.set_auto_prompt(uid, new_val)
    current = await db.get_image_model(uid)
    await call.message.edit_reply_markup(reply_markup=kb.models_kb(current, new_val))
    await call.answer("Авто-промпт " + ("включён" if new_val else "выключен"))


# ---------- Объединение двух фото (человек + сцена) ----------
# Обработчики этого сценария объявлены ВЫШЕ общих обработчиков фото, чтобы
# во время сценария фото перехватывались именно здесь (порядок регистрации).

@router.message(F.text == "🧩 Фото с человеком")
async def combine_start(message: Message, state: FSMContext):
    await state.set_state(Combine.wait_base)
    _reset_session(message.from_user.id)
    await message.answer(
        "<b>Добавлю человека на фото</b> ✨\n\n"
        "Используй только фото, на которые у тебя есть права (свои снимки, "
        "ты сам(а) или люди, давшие согласие) 🙏🏻\n\n"
        "<b>Шаг 1 из 3.</b> Пришли <b>основное фото</b> — сцену или фон, "
        "куда добавить человека.",
        reply_markup=kb.cancel_kb(),
    )


@router.message(Combine.wait_base, F.photo)
async def combine_base(message: Message, state: FSMContext):
    img = await _download_photo(message)
    await state.update_data(base=img)
    await state.set_state(Combine.wait_person)
    await message.answer(
        "Принял ♥️\n\n<b>Шаг 2 из 3.</b> Теперь пришли <b>фото человека</b> "
        "(или объекта), которого добавить на первое фото.",
        reply_markup=kb.cancel_kb(),
    )


@router.message(Combine.wait_base)
async def combine_base_invalid(message: Message):
    await message.answer("Пришли, пожалуйста, именно фото.")


@router.message(Combine.wait_person, F.photo)
async def combine_person(message: Message, state: FSMContext):
    img = await _download_photo(message)
    await state.update_data(person=img)
    await state.set_state(Combine.wait_prompt)
    await message.answer(
        "Принял ♥️\n\n<b>Шаг 3 из 3.</b> Опиши, что сделать, или отправь "
        "<b>«-»</b> — подберу сам.\n\n"
        "Например: <i>«добавь человека со второго фото в комнату, чтобы стоял "
        "у окна»</i>",
        reply_markup=kb.cancel_kb(),
    )


@router.message(Combine.wait_person)
async def combine_person_invalid(message: Message):
    await message.answer("Пришли, пожалуйста, именно фото.")


@router.message(Combine.wait_prompt, F.text)
async def combine_prompt(message: Message, state: FSMContext):
    data = await state.get_data()
    base = data.get("base")
    person = data.get("person")
    await state.clear()
    if not base or not person:
        await message.answer("Ой, фото потерялось. Давай заново 🙏🏻")
        return
    instr = message.text.strip()
    if instr == "-" or len(instr) < 2:
        instr = (
            "Органично добавь человека со второго изображения на первое, "
            "сохранив естественные освещение, тени, перспективу и пропорции."
        )
    prompt = (
        "Первое изображение — это сцена/фон. Второе изображение — человек "
        f"(или объект), которого нужно поместить в первое. Задача: {instr}"
    )
    # Для фото с людьми используем Gemini (мягкая модерация). Если выбран
    # строгий GPT — подменяем на Nano Banana Pro.
    sel = get_model(await db.get_image_model(message.from_user.id))
    use_key = sel.key if sel.provider == "google" else "pro"
    await _do_generation(message, prompt, images=[base, person], model_key=use_key)


# ---------- Видео (Sora 2) ----------

@router.message(F.text == "🎬 Видео (Sora)")
async def video_start(message: Message, state: FSMContext):
    await state.set_state(Video.wait_prompt)
    _reset_session(message.from_user.id)
    await message.answer(
        "<b>Сделаю видео (Sora 2)</b> ✨\n\n"
        "Опиши ролик — будет ~4 сек, вертикальный, под Reels/Shorts.\n\n"
        "Например: <i>«рюкзак крупным планом на столе, медленное вращение, "
        "мягкий студийный свет»</i>\n\n"
        f"Видео стоит <b>{config.VIDEO_COST}</b>💎 и готовится 1–3 минуты. "
        "Реальных людей Sora не делает 🙏🏻",
        reply_markup=kb.cancel_kb(),
    )


@router.message(Video.wait_prompt, F.text)
async def video_prompt(message: Message, state: FSMContext):
    await state.clear()
    prompt = message.text.strip()
    if len(prompt) < 2:
        await message.answer("Опиши видео чуть подробнее.")
        return
    await _do_video(message, prompt)


# ---------- Чат с Grok ----------

@router.message(F.text == "💬 Чат с Grok")
async def grok_start(message: Message, state: FSMContext):
    await state.set_state(Chat.active)
    _chat_history.pop(message.from_user.id, None)
    _reset_session(message.from_user.id)
    await message.answer(
        "<b>Чат с Grok</b> ✨\n\n"
        "Спрашивай что угодно — помогу с идеями, текстами, описаниями товаров. "
        "Я помню наш диалог ♥️\n\n"
        f"Сообщение — <b>{config.CHAT_COST}</b>💎.\n\n"
        "Выйти — «Отмена» или любая кнопка меню.",
        reply_markup=kb.cancel_kb(),
    )


@router.message(
    Chat.active,
    F.text & ~F.text.in_(MENU_TEXTS) & ~F.text.startswith("/"),
)
async def chat_message(message: Message, state: FSMContext):
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    if not user:
        user = await db.create_user(
            user_id, message.from_user.username, message.from_user.first_name
        )
    if user["is_banned"]:
        await message.answer("Доступ ограничён.")
        return

    is_admin = user_id in config.ADMIN_IDS
    cost = config.CHAT_COST
    available = await db.available_credits(user_id)
    if not is_admin and available < cost:
        await message.answer(
            f"Сообщение стоит <b>{cost}</b>💎, а у тебя <b>{available}</b>.\n"
            "Оформи подписку:",
            reply_markup=kb.buy_more_kb(),
        )
        return

    history = _chat_history.setdefault(user_id, [])
    history.append({"role": "user", "content": message.text})
    messages = [
        {
            "role": "system",
            "content": "Ты — Grok, дружелюбный и остроумный ассистент. "
            "Отвечай по-русски, ясно и по делу.",
        }
    ] + history[-_CHAT_HISTORY_LIMIT:]

    status = await message.answer("💬 Grok думает…")
    try:
        reply = await grok_client.chat(messages)
    except grok_client.ChatError as exc:
        await status.edit_text(f"⚠️ {exc}")
        return
    except Exception:
        await status.edit_text("⚠️ Не удалось получить ответ. Попробуйте ещё раз.")
        return

    history.append({"role": "assistant", "content": reply})
    history[:] = history[-_CHAT_HISTORY_LIMIT:]  # не даём истории расти бесконечно
    if not is_admin:
        await db.consume(user_id, cost)
    await db.record_generation(user_id, "[grok-chat]")

    try:
        await status.delete()
    except Exception:
        pass

    # Без HTML-парсинга, чтобы спецсимволы в ответе не ломали отправку
    await message.answer(reply[:4000], parse_mode=None, reply_markup=kb.cancel_kb())


# ---------- Генерация по тексту ----------

async def _new_image_from_text(message: Message, state: FSMContext, idea: str):
    """Новый рисунок по тексту: либо проверка промпта (Grok), либо сразу генерация."""
    user_id = message.from_user.id
    _reset_session(user_id)
    if await db.get_auto_prompt(user_id):
        status = await message.answer("Подбираю детальный промпт…")
        try:
            prompt = await _grok_make_prompt(idea)
        except Exception:
            # Если Grok недоступен — генерируем по исходному тексту
            await state.clear()
            await message.answer("(промпт не улучшился, рисую по твоему тексту)")
            await _do_generation(message, idea)
            return
        await state.set_state(PromptReview.review)
        await state.update_data(idea=idea, prompt=prompt)
        try:
            await status.delete()
        except Exception:
            pass
        await _show_prompt_review(message, prompt)
    else:
        await state.clear()
        await _do_generation(message, idea)


async def _edit_from_photo(
    message: Message, state: FSMContext, image: bytes, instruction: str
):
    """Редактирование фото: проверка инструкции (Grok) либо сразу правка."""
    user_id = message.from_user.id
    if await db.get_auto_prompt(user_id):
        status = await message.answer("Уточняю, что изменить…")
        try:
            prompt = await _grok_make_prompt(instruction, edit=True)
        except Exception:
            await state.clear()
            await _do_generation(message, instruction, images=[image], is_edit=True)
            return
        await state.set_state(PromptReview.review)
        await state.update_data(
            idea=instruction, prompt=prompt, image=image, is_edit=True
        )
        try:
            await status.delete()
        except Exception:
            pass
        await _show_prompt_review(message, prompt, is_edit=True)
    else:
        await state.clear()
        await _do_generation(message, instruction, images=[image], is_edit=True)


async def _show_prompt_review(message: Message, prompt: str, is_edit: bool = False):
    if is_edit:
        text = (
            f"<b>Что изменю на фото:</b>\n\n<i>{prompt}</i>\n\n"
            "Применяем или внесёшь правки?\n"
            "Лицо, поза и ракурс сохранятся ♥️"
        )
    else:
        text = (
            f"<b>Вот мой промпт:</b>\n\n<i>{prompt}</i>\n\n"
            "Создаём или внесёшь правки? ✨"
        )
    await message.answer(text, reply_markup=kb.prompt_review_kb())


# Нажали «🎨 Сгенерировать» → новый рисунок с нуля.
@router.message(Gen.waiting_prompt, F.text)
async def handle_fresh_prompt(message: Message, state: FSMContext):
    prompt = message.text.strip()
    if len(prompt) < 2:
        await message.answer("Опиши картинку чуть подробнее.")
        return
    await _new_image_from_text(message, state, prompt)


# Свободный текст без активного состояния. Если в нити уже есть картинка —
# это ПРАВКА предыдущего результата (бот «помнит» диалог). Иначе — новый рисунок.
@router.message(
    StateFilter(None),
    F.text & ~F.text.in_(MENU_TEXTS) & ~F.text.startswith("/"),
)
async def handle_text_prompt(message: Message, state: FSMContext):
    prompt = message.text.strip()
    if len(prompt) < 2:
        await message.answer("Опиши чуть подробнее.")
        return
    user_id = message.from_user.id
    base = _session_image.get(user_id)
    if base is not None:
        # Правка по нити: накладываем на накопленную картинку (без авто-промпта)
        await _do_generation(message, prompt, images=[base], edit_followup=True)
    else:
        await _new_image_from_text(message, state, prompt)


# ----- Проверка/правка предложенного промпта -----

@router.callback_query(PromptReview.review, F.data == "gen_go")
async def review_go(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    prompt = data.get("prompt", "")
    image = data.get("image")
    is_edit = data.get("is_edit", False)
    await state.clear()
    await call.answer("Генерирую…")
    _reset_session(call.from_user.id)
    if image is not None:
        await _do_generation(
            call.message, prompt, images=[image], is_edit=True,
            user_id=call.from_user.id,
        )
    else:
        await _do_generation(call.message, prompt, user_id=call.from_user.id)


@router.callback_query(PromptReview.review, F.data == "gen_edit")
async def review_edit(call: CallbackQuery):
    await call.message.answer(
        "Напиши, что поправить в промпте — перепишу с учётом правки ✨"
    )
    await call.answer()


@router.callback_query(PromptReview.review, F.data == "gen_regen")
async def review_regen(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    idea = data.get("idea", "")
    current = data.get("prompt", "")
    is_edit = data.get("is_edit", False)
    await call.answer("Готовлю другой вариант…")
    try:
        prompt = await _grok_make_prompt(idea, current=current, edit=is_edit)
    except Exception:
        await call.message.answer("⚠️ Не удалось получить вариант, попробуйте ещё раз.")
        return
    await state.update_data(prompt=prompt)
    await _show_prompt_review(call.message, prompt, is_edit=is_edit)


@router.message(PromptReview.review, F.text & ~F.text.in_(MENU_TEXTS) & ~F.text.startswith("/"))
async def review_correction(message: Message, state: FSMContext):
    data = await state.get_data()
    idea = data.get("idea", "")
    current = data.get("prompt", "")
    is_edit = data.get("is_edit", False)
    status = await message.answer("Дорабатываю…")
    try:
        prompt = await _grok_make_prompt(
            idea, current=current, correction=message.text.strip(), edit=is_edit
        )
    except Exception:
        await status.edit_text("Не вышло доработать, попробуй ещё раз 🙏🏻")
        return
    await state.update_data(prompt=prompt)
    try:
        await status.delete()
    except Exception:
        pass
    await _show_prompt_review(message, prompt, is_edit=is_edit)


@router.callback_query(F.data == "new_image")
async def new_image(call: CallbackQuery, state: FSMContext):
    await state.set_state(Gen.waiting_prompt)
    _reset_session(call.from_user.id)
    await call.message.answer(
        "Начинаем с чистого листа! Опиши, что нарисовать ✨",
        reply_markup=kb.cancel_kb(),
    )
    await call.answer()


# ---------- Редактирование фото ----------

@router.message(F.photo, F.caption)
async def handle_photo_with_caption(message: Message, state: FSMContext):
    await state.clear()
    _reset_session(message.from_user.id)
    image_bytes = await _download_photo(message)
    await _edit_from_photo(message, state, image_bytes, message.caption.strip())


@router.message(F.photo)
async def handle_photo_no_caption(message: Message, state: FSMContext):
    _reset_session(message.from_user.id)
    image_bytes = await _download_photo(message)
    await state.set_state(Gen.waiting_edit_caption)
    await state.update_data(image=image_bytes)
    await message.answer(
        "Фото вижу! Напиши, что с ним сделать.\n"
        "Например: <i>«сделай в стиле акварели»</i> или "
        "<i>«замени фон на горы»</i> ✨",
        reply_markup=kb.cancel_kb(),
    )


@router.message(Gen.waiting_edit_caption, F.text)
async def handle_edit_caption(message: Message, state: FSMContext):
    data = await state.get_data()
    image_bytes = data.get("image")
    await state.clear()
    if not image_bytes:
        await message.answer("Фото потерялось. Пришли его ещё раз 🙏🏻")
        return
    await _edit_from_photo(message, state, image_bytes, message.text.strip())


# ---------- Вспомогательное ----------

async def _download_photo(message: Message) -> bytes:
    photo = message.photo[-1]  # максимальное разрешение
    buf = io.BytesIO()
    await message.bot.download(photo, destination=buf)
    return buf.getvalue()


async def _do_generation(
    message: Message,
    prompt: str,
    images: list[bytes] | None = None,
    edit_followup: bool = False,
    is_edit: bool = False,
    user_id: int | None = None,
    model_key: str | None = None,
):
    # user_id можно передать явно (например, при вызове из callback-кнопки)
    user_id = user_id or message.from_user.id
    user = await db.get_user(user_id)
    if not user:
        user = await db.create_user(
            user_id, message.from_user.username, message.from_user.first_name
        )
    if user["is_banned"]:
        await message.answer("Доступ ограничён.")
        return

    # Админы генерируют безлимитно и бесплатно (для тестов)
    is_admin = user_id in config.ADMIN_IDS

    # Первые бесплатные генерации новичка — на Premium (GPT Image 2), бесплатно.
    # Не применяем к принудительной модели (например «Фото с человеком» → Gemini).
    free_premium_left = 0 if is_admin else await db.get_free_premium(user_id)
    use_free_premium = free_premium_left > 0 and model_key is None

    if use_free_premium:
        model = get_model("gptpro")
        cost = 0
    elif model_key:
        model = get_model(model_key)
        cost = model.cost
    else:
        model = get_model(await db.get_image_model(user_id))
        cost = model.cost

    available = await db.available_credits(user_id)
    if not is_admin and not use_free_premium and available < cost:
        await message.answer(
            f"На «{model.title}» нужно <b>{cost}</b>💎, а у тебя <b>{available}</b>.\n\n"
            "Оформи подписку или выбери модель подешевле в «Нейросеть».",
            reply_markup=kb.buy_more_kb(),
        )
        return

    # Для правки по нити формируем промпт с учётом предыдущих шагов
    if (edit_followup or is_edit) and images and len(images) == 1:
        context = ""
        if edit_followup:
            history = _session_history.get(user_id, [])
            if history:
                context = (
                    "Ранее уже сделаны правки: "
                    + "; ".join(history[-_HISTORY_LIMIT:])
                    + ". "
                )
        # Жёсткое сохранение личности и ракурса при редактировании фото
        gen_prompt = (
            "Отредактируй это изображение строго по инструкции. КРИТИЧЕСКИ ВАЖНО "
            "сохранить БЕЗ ИЗМЕНЕНИЙ: лицо и внешность человека (черты, причёску, "
            "телосложение), позу, ракурс и угол съёмки, кадрирование и общую "
            "композицию. Меняй ТОЛЬКО то, что указано, не перерисовывай остальное. "
            + context
            + f"Инструкция: {prompt}"
        )
    else:
        gen_prompt = prompt

    status = await message.answer(
        f"Рисую через «{model.title}»… пара секунд ✨"
    )
    try:
        if model.provider == "openai":
            result = await gpt_image_client.generate_image(
                gen_prompt, images=images, model=model.model_id,
                size=model.size, quality=model.quality,
            )
        elif images and len(images) > 1:
            result = await generate_with_images(
                gen_prompt, images, model=model.model_id
            )
        elif images:
            result = await generate_image(
                gen_prompt, image_bytes=images[0], model=model.model_id
            )
        else:
            result = await generate_image(gen_prompt, model=model.model_id)
    except (GenerationError, gpt_image_client.GenerationError) as exc:
        await status.edit_text(f"⚠️ {exc}")
        return
    except Exception:
        await status.edit_text("Не вышло нарисовать, попробуй ещё раз 🙏🏻")
        return

    # Списываем: бесплатную премиум-генерацию ИЛИ кристаллы (у обычных юзеров)
    if not is_admin:
        if use_free_premium:
            await db.consume_free_premium(user_id)
        else:
            await db.consume(user_id, cost)
    await db.record_generation(user_id, prompt)

    # Сохраняем нить: результат становится базой для следующих правок,
    # инструкцию добавляем в историю диалога
    _session_image[user_id] = result
    hist = _session_history.setdefault(user_id, [])
    hist.append(prompt[:200])
    hist[:] = hist[-_HISTORY_LIMIT:]  # не даём истории расти бесконечно
    # ограничиваем число хранимых в памяти картинок (защита от утечки)
    if len(_session_image) > 500:
        oldest = next(iter(_session_image))
        _session_image.pop(oldest, None)
        _session_history.pop(oldest, None)

    try:
        await status.delete()
    except Exception:
        pass

    if is_admin:
        balance_line = "Режим админа: безлимит ∞"
    elif use_free_premium:
        left_fp = free_premium_left - 1
        balance_line = (
            f"🌟 Бесплатная премиум-генерация! Осталось бесплатных: <b>{left_fp}</b>"
            if left_fp > 0 else
            "🌟 Это была последняя бесплатная премиум-генерация. Дальше — по подписке ♥️"
        )
    else:
        left = await db.total_credits(user_id)
        balance_line = f"Осталось: <b>{left}</b>💎"

    await message.answer_photo(
        BufferedInputFile(result, filename="result.png"),
        caption=(
            f"Вжух — готово! ✨\n\n{balance_line}\n\n"
            "Напиши, что поправить (например «добавь тёплый закатный свет»), "
            "и я переделаю это же фото.\n"
            "Или жми «Новый рисунок» для новой картинки."
        ),
        reply_markup=kb.result_kb(),
    )


async def _do_video(message: Message, prompt: str):
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    if not user:
        user = await db.create_user(
            user_id, message.from_user.username, message.from_user.first_name
        )
    if user["is_banned"]:
        await message.answer("Доступ ограничён.")
        return

    is_admin = user_id in config.ADMIN_IDS
    cost = config.VIDEO_COST
    available = await db.available_credits(user_id)
    if not is_admin and available < cost:
        await message.answer(
            f"На видео нужно <b>{cost}</b>💎, а у тебя <b>{available}</b>.\n\n"
            "Оформи подписку:",
            reply_markup=kb.buy_more_kb(),
        )
        return

    status = await message.answer(
        "Колдую над видео… 1–3 минуты, подожди немного ✨"
    )
    try:
        data = await generate_video(prompt)
    except VideoError as exc:
        await status.edit_text(f"⚠️ {exc}")
        return
    except Exception:
        await status.edit_text("Не вышло сделать видео, попробуй позже 🙏🏻")
        return

    if not is_admin:
        await db.consume(user_id, cost)
    await db.record_generation(user_id, f"[video] {prompt}")

    try:
        await status.delete()
    except Exception:
        pass

    if is_admin:
        balance_line = "Режим админа: безлимит ∞"
    else:
        left = await db.total_credits(user_id)
        balance_line = f"Осталось: <b>{left}</b>💎"

    await message.answer_video(
        BufferedInputFile(data, filename="sora.mp4"),
        caption=(
            f"Готово! ✨\n\n{balance_line}\n\n"
            "«Видео (Sora)» — чтобы сделать ещё ♥️"
        ),
        reply_markup=kb.main_menu(),
    )


# Фолбэк: всё, что не текст и не фото (голос, стикер, файл, кружок) — подсказка.
# Зарегистрирован последним, поэтому ловит только необработанное.
@router.message()
async def fallback(message: Message):
    await message.answer(
        "Я работаю с текстом и фото 🙂\n"
        "Опиши картинку словами или пришли фото — или выбери действие в меню.",
        reply_markup=kb.main_menu(),
    )
