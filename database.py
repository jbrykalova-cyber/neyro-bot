"""Слой работы с БД (SQLite через aiosqlite).

Хранит пользователей, баланс генераций, платежи и историю генераций.
"""
from __future__ import annotations

import time
import aiosqlite

import config

_db: aiosqlite.Connection | None = None


async def init() -> None:
    """Открывает соединение и создаёт таблицы."""
    global _db
    _db = await aiosqlite.connect(config.DB_PATH)
    _db.row_factory = aiosqlite.Row
    await _db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id        INTEGER PRIMARY KEY,
            username       TEXT,
            first_name     TEXT,
            balance        INTEGER NOT NULL DEFAULT 0,   -- купленные генерации
            free_left      INTEGER NOT NULL DEFAULT 0,   -- остаток бесплатных
            referrer_id    INTEGER,
            total_generated INTEGER NOT NULL DEFAULT 0,
            is_banned      INTEGER NOT NULL DEFAULT 0,
            created_at     INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS payments (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL,
            tariff_id   TEXT NOT NULL,
            amount_rub  INTEGER NOT NULL,
            credits     INTEGER NOT NULL,
            charge_id   TEXT,
            created_at  INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS generations (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL,
            prompt      TEXT,
            created_at  INTEGER NOT NULL
        );
        """
    )
    # Миграция: выбранная пользователем модель генерации (добавляем, если нет)
    try:
        await _db.execute(
            "ALTER TABLE users ADD COLUMN image_model TEXT DEFAULT 'default'"
        )
    except Exception:
        pass  # колонка уже существует
    # Миграция: авто-улучшение промпта через Grok (вкл по умолчанию)
    try:
        await _db.execute(
            "ALTER TABLE users ADD COLUMN auto_prompt INTEGER DEFAULT 1"
        )
    except Exception:
        pass
    # Миграция: подписка (срок, месячный лимит, израсходовано за период)
    for col in (
        "sub_until INTEGER DEFAULT 0",
        "sub_limit INTEGER DEFAULT 0",
        "sub_used INTEGER DEFAULT 0",
    ):
        try:
            await _db.execute(f"ALTER TABLE users ADD COLUMN {col}")
        except Exception:
            pass
    # Уникальность платежа по charge_id — защита от двойного начисления
    try:
        await _db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_charge "
            "ON payments(charge_id)"
        )
    except Exception:
        pass
    # Бесплатные премиум-генерации для новичков (по умолчанию 3)
    try:
        await _db.execute(
            "ALTER TABLE users ADD COLUMN free_premium INTEGER DEFAULT 3"
        )
    except Exception:
        pass
    await _db.commit()


async def get_free_premium(user_id: int) -> int:
    cur = await _db.execute(
        "SELECT free_premium FROM users WHERE user_id = ?", (user_id,)
    )
    r = await cur.fetchone()
    return r["free_premium"] if r and r["free_premium"] is not None else 0


async def consume_free_premium(user_id: int) -> None:
    await _db.execute(
        "UPDATE users SET free_premium = MAX(0, free_premium - 1), "
        "total_generated = total_generated + 1 WHERE user_id = ?",
        (user_id,),
    )
    await _db.commit()


def _sub_remaining(user, now: int) -> int:
    """Сколько генераций осталось по активной подписке."""
    if user["sub_until"] and now < user["sub_until"]:
        return max(0, user["sub_limit"] - user["sub_used"])
    return 0


async def subscription_info(user_id: int) -> dict:
    """Статус подписки для профиля."""
    user = await get_user(user_id)
    now = int(time.time())
    if not user:
        return {"active": False, "remaining": 0, "days_left": 0, "bonus": 0}
    active = bool(user["sub_until"] and now < user["sub_until"])
    days_left = max(0, (user["sub_until"] - now) // 86400) if active else 0
    return {
        "active": active,
        "remaining": _sub_remaining(user, now),
        "days_left": days_left,
        "bonus": user["free_left"] + user["balance"],
    }


async def available_credits(user_id: int) -> int:
    """Всего доступно генераций: бонусные (не сгорают) + остаток подписки."""
    user = await get_user(user_id)
    if not user:
        return 0
    now = int(time.time())
    return user["free_left"] + user["balance"] + _sub_remaining(user, now)


async def consume(user_id: int, n: int = 1) -> bool:
    """Списывает n генераций: сначала бонусные, потом из подписки."""
    user = await get_user(user_id)
    if not user:
        return False
    now = int(time.time())
    if user["free_left"] + user["balance"] + _sub_remaining(user, now) < n:
        return False
    rem = n
    free_spend = min(user["free_left"], rem)
    rem -= free_spend
    bal_spend = min(user["balance"], rem)
    rem -= bal_spend
    sub_spend = rem  # остаток берём из подписки
    await _db.execute(
        """UPDATE users
           SET free_left = free_left - ?, balance = balance - ?,
               sub_used = sub_used + ?, total_generated = total_generated + 1
           WHERE user_id = ?""",
        (free_spend, bal_spend, sub_spend, user_id),
    )
    await _db.commit()
    return True


async def activate_subscription(user_id: int, monthly_limit: int, days: int = 30) -> None:
    """Включает/продлевает подписку: новый период на days дней с лимитом."""
    now = int(time.time())
    user = await get_user(user_id)
    base = now
    if user and user["sub_until"] and user["sub_until"] > now:
        base = user["sub_until"]  # продлеваем от текущего конца
    until = base + days * 86400
    await _db.execute(
        "UPDATE users SET sub_until = ?, sub_limit = ?, sub_used = 0 WHERE user_id = ?",
        (until, monthly_limit, user_id),
    )
    await _db.commit()


async def get_auto_prompt(user_id: int) -> bool:
    cur = await _db.execute(
        "SELECT auto_prompt FROM users WHERE user_id = ?", (user_id,)
    )
    row = await cur.fetchone()
    return bool(row["auto_prompt"]) if row and row["auto_prompt"] is not None else True


async def set_auto_prompt(user_id: int, enabled: bool) -> None:
    await _db.execute(
        "UPDATE users SET auto_prompt = ? WHERE user_id = ?",
        (1 if enabled else 0, user_id),
    )
    await _db.commit()


async def get_image_model(user_id: int) -> str:
    cur = await _db.execute(
        "SELECT image_model FROM users WHERE user_id = ?", (user_id,)
    )
    row = await cur.fetchone()
    return (row["image_model"] if row and row["image_model"] else "default")


async def set_image_model(user_id: int, key: str) -> None:
    await _db.execute(
        "UPDATE users SET image_model = ? WHERE user_id = ?", (key, user_id)
    )
    await _db.commit()


async def close() -> None:
    if _db:
        await _db.close()


# ---------- Пользователи ----------

async def get_user(user_id: int) -> aiosqlite.Row | None:
    cur = await _db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    return await cur.fetchone()


async def create_user(
    user_id: int,
    username: str | None,
    first_name: str | None,
    referrer_id: int | None = None,
) -> aiosqlite.Row:
    """Создаёт пользователя, если его ещё нет. Возвращает запись."""
    existing = await get_user(user_id)
    if existing:
        return existing
    await _db.execute(
        """INSERT OR IGNORE INTO users (user_id, username, first_name, free_left,
                              referrer_id, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            user_id,
            username,
            first_name,
            config.FREE_GENERATIONS,
            referrer_id,
            int(time.time()),
        ),
    )
    await _db.commit()
    return await get_user(user_id)


async def total_credits(user_id: int) -> int:
    """Сколько всего генераций доступно (бонусные + остаток подписки)."""
    return await available_credits(user_id)


async def consume_credit(user_id: int) -> bool:
    """Списывает одну генерацию (сначала бесплатные). True если получилось."""
    user = await get_user(user_id)
    if not user:
        return False
    if user["free_left"] > 0:
        await _db.execute(
            "UPDATE users SET free_left = free_left - 1 WHERE user_id = ?",
            (user_id,),
        )
    elif user["balance"] > 0:
        await _db.execute(
            "UPDATE users SET balance = balance - 1 WHERE user_id = ?",
            (user_id,),
        )
    else:
        return False
    await _db.execute(
        "UPDATE users SET total_generated = total_generated + 1 WHERE user_id = ?",
        (user_id,),
    )
    await _db.commit()
    return True


async def consume_credits(user_id: int, n: int) -> bool:
    """Списывает сразу n генераций (для видео). True если хватило баланса."""
    user = await get_user(user_id)
    if not user:
        return False
    if user["free_left"] + user["balance"] < n:
        return False
    free_spend = min(user["free_left"], n)
    bal_spend = n - free_spend
    await _db.execute(
        """UPDATE users
           SET free_left = free_left - ?, balance = balance - ?,
               total_generated = total_generated + 1
           WHERE user_id = ?""",
        (free_spend, bal_spend, user_id),
    )
    await _db.commit()
    return True


async def add_balance(user_id: int, credits: int) -> None:
    await _db.execute(
        "UPDATE users SET balance = balance + ? WHERE user_id = ?",
        (credits, user_id),
    )
    await _db.commit()


async def set_banned(user_id: int, banned: bool) -> None:
    await _db.execute(
        "UPDATE users SET is_banned = ? WHERE user_id = ?",
        (1 if banned else 0, user_id),
    )
    await _db.commit()


# ---------- Платежи / генерации ----------

async def record_payment(
    user_id: int, tariff_id: str, amount_rub: int, credits: int, charge_id: str
) -> None:
    await _db.execute(
        """INSERT INTO payments (user_id, tariff_id, amount_rub, credits,
                                 charge_id, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (user_id, tariff_id, amount_rub, credits, charge_id, int(time.time())),
    )
    await _db.commit()


async def payment_exists(charge_id: str) -> bool:
    """Проверяет, был ли уже зачтён платёж с таким charge_id (анти-дабл)."""
    cur = await _db.execute(
        "SELECT 1 FROM payments WHERE charge_id = ? LIMIT 1", (charge_id,)
    )
    return await cur.fetchone() is not None


async def credit_payment(
    user_id: int, tariff_id: str, amount_rub: int, credits: int, charge_id: str
) -> bool:
    """Атомарно зачисляет платёж и активирует подписку.

    Возвращает True, если начислено сейчас; False — если платёж уже был
    зачтён (сработала защита уникального индекса по charge_id).
    """
    try:
        await _db.execute(
            """INSERT INTO payments (user_id, tariff_id, amount_rub, credits,
                                     charge_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, tariff_id, amount_rub, credits, charge_id, int(time.time())),
        )
        await _db.commit()
    except Exception:
        return False  # дубликат charge_id — уже начислено
    await activate_subscription(user_id, credits)
    return True


async def record_generation(user_id: int, prompt: str) -> None:
    await _db.execute(
        "INSERT INTO generations (user_id, prompt, created_at) VALUES (?, ?, ?)",
        (user_id, prompt[:500], int(time.time())),
    )
    await _db.commit()


# ---------- Статистика / рассылка ----------

async def stats() -> dict:
    cur = await _db.execute("SELECT COUNT(*) AS c FROM users")
    users = (await cur.fetchone())["c"]
    cur = await _db.execute("SELECT COUNT(*) AS c FROM generations")
    gens = (await cur.fetchone())["c"]
    cur = await _db.execute("SELECT COALESCE(SUM(amount_rub),0) AS s FROM payments")
    revenue = (await cur.fetchone())["s"]
    cur = await _db.execute("SELECT COUNT(*) AS c FROM payments")
    paid = (await cur.fetchone())["c"]
    day_ago = int(time.time()) - 86400
    cur = await _db.execute(
        "SELECT COUNT(*) AS c FROM users WHERE created_at >= ?", (day_ago,)
    )
    new_today = (await cur.fetchone())["c"]
    return {
        "users": users,
        "generations": gens,
        "revenue": revenue,
        "payments": paid,
        "new_today": new_today,
    }


async def all_user_ids() -> list[int]:
    cur = await _db.execute("SELECT user_id FROM users WHERE is_banned = 0")
    return [r["user_id"] for r in await cur.fetchall()]


async def referral_count(user_id: int) -> int:
    cur = await _db.execute(
        "SELECT COUNT(*) AS c FROM users WHERE referrer_id = ?", (user_id,)
    )
    return (await cur.fetchone())["c"]
