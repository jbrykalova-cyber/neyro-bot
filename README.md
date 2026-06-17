# 🎨 Neyro Bot — Telegram-бот генерации фото через Nano Banana

Telegram-бот, который генерирует и редактирует изображения нейросетью
**Nano Banana** (Google Gemini `gemini-2.5-flash-image`) и продаёт пакеты
генераций за рубли через **ЮKassa**.

Аналог [@neyrosetkabot](https://t.me/neyrosetkabot).

## Возможности

- 🎨 Генерация картинок по текстовому описанию
- 📸 Редактирование загруженного фото по инструкции (фон, стиль, объекты)
- 🎁 Бесплатные генерации новым пользователям
- 💎 Тарифные пакеты генераций с оплатой через ЮKassa
- 👥 Реферальная система (бонусы за приглашённых друзей)
- 👤 Профиль с балансом и статистикой
- 🛠 Админ-панель: статистика, начисление, бан, рассылка

## Установка

```bash
cd neyro-bot
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # затем заполните .env
python bot.py
```

## Настройка `.env`

| Переменная | Где взять |
|---|---|
| `BOT_TOKEN` | [@BotFather](https://t.me/BotFather) → /newbot |
| `PAYMENT_PROVIDER_TOKEN` | @BotFather → ваш бот → Payments → подключить **ЮKassa** |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/app/apikey) |
| `ADMIN_IDS` | ваш Telegram ID (узнать у [@userinfobot](https://t.me/userinfobot)) |

Чеки 54-ФЗ (необязательно): заполните `SHOP_INN` и `RECEIPT_EMAIL` —
тогда в счёт автоматически добавится чек для ЮKassa.

## Тарифы

Пакеты и цены настраиваются в [`tariffs.py`](tariffs.py). По умолчанию
4 пакета: Старт / Стандарт / Профи / Максимум.

## Структура проекта

```
neyro-bot/
├── bot.py              # запуск (long polling)
├── config.py           # настройки из .env
├── tariffs.py          # пакеты генераций
├── database.py         # SQLite (пользователи, платежи, история)
├── gemini_client.py    # вызов Nano Banana / Gemini
├── keyboards.py        # клавиатуры
└── handlers/
    ├── start.py        # /start, меню, профиль, рефералы
    ├── generation.py   # генерация и редактирование
    ├── payments.py     # оплата через ЮKassa
    └── admin.py        # админ-панель
```

## Команды бота

- `/start` — запуск, `/profile` — баланс, `/buy` — купить,
  `/referral` — пригласить друзей, `/help` — помощь
- Админ: `/admin`, `/stats`, `/give <id> <n>`, `/ban <id>`, `/broadcast <текст>`

## Заметки по продакшену

- Бот работает на long polling. Для продакшена удобно завернуть в `systemd`
  или Docker; при больших нагрузках перейдите на webhook.
- SQLite подходит для старта; при росте — миграция на PostgreSQL.
- ЮKassa требует подключённого магазина и прохождения модерации в @BotFather.
- В тестовом режиме ЮKassa используйте тестовый provider token и
  [тестовые карты](https://yookassa.ru/developers/payment-acceptance/testing-and-going-live/testing).
