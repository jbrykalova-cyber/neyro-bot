"""Конфигурация бота: читается из переменных окружения (.env)."""
import os
from dotenv import load_dotenv

load_dotenv()


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# ===== Telegram =====
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
PAYMENT_PROVIDER_TOKEN = os.getenv("PAYMENT_PROVIDER_TOKEN", "")
ADMIN_IDS = {
    int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x
}

# ===== Gemini / Nano Banana =====
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-image")
# Базовый URL API. Пусто = напрямую к Google. Для российского прокси-агрегатора
# (ProxyAPI) укажите https://api.proxyapi.ru/google
GEMINI_BASE_URL = os.getenv("GEMINI_BASE_URL", "")

# ===== Sora 2 (генерация видео, OpenAI) =====
# Ключ для OpenAI-эндпоинта. Через ProxyAPI — тот же ключ, что и для картинок.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "") or GEMINI_API_KEY
# База OpenAI API. Для ProxyAPI: https://api.proxyapi.ru/openai/v1
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "")
# Модель Sora: sora-2 или sora-2-pro (дороже/качественнее)
SORA_MODEL = os.getenv("SORA_MODEL", "sora-2")

# ===== Grok (чат, xAI через OpenRouter ProxyAPI) =====
# Для ProxyAPI: https://api.proxyapi.ru/openrouter/v1
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "")
GROK_MODEL = os.getenv("GROK_MODEL", "x-ai/grok-4.20")

# ===== Экономика =====
FREE_GENERATIONS = _get_int("FREE_GENERATIONS", 3)
REFERRAL_BONUS = _get_int("REFERRAL_BONUS", 3)
# Сколько генераций «стоит» одно видео (видео дороже картинки)
VIDEO_COST = _get_int("VIDEO_COST", 10)
# Сколько генераций «стоит» одно сообщение в чате с Grok
CHAT_COST = _get_int("CHAT_COST", 1)

# ===== Прочее =====
DB_PATH = os.getenv("DB_PATH", "bot.db")
SHOP_INN = os.getenv("SHOP_INN", "")
RECEIPT_EMAIL = os.getenv("RECEIPT_EMAIL", "")

# Валюта платежей
CURRENCY = "RUB"

# ЮKassa API (checkout-ссылка со всеми способами оплаты: СБП, Т-Банк, карты)
YOOKASSA_SHOP_ID = os.getenv("YOOKASSA_SHOP_ID", "")
YOOKASSA_SECRET_KEY = os.getenv("YOOKASSA_SECRET_KEY", "")
# Куда вернуть пользователя после оплаты
BOT_USERNAME = os.getenv("BOT_USERNAME", "pomogatorphoto_bot")


def validate() -> None:
    """Проверяет, что заданы обязательные настройки."""
    missing = []
    if not BOT_TOKEN:
        missing.append("BOT_TOKEN")
    if not GEMINI_API_KEY:
        missing.append("GEMINI_API_KEY")
    if missing:
        raise RuntimeError(
            "Не заданы обязательные переменные окружения: "
            + ", ".join(missing)
            + ". Скопируйте .env.example в .env и заполните."
        )
