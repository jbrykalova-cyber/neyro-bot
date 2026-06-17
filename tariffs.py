"""Тарифы: месячные подписки. credits = лимит генераций (💎) на 30 дней."""
from __future__ import annotations

from dataclasses import dataclass

# Длительность подписки в днях
SUB_DAYS = 30


@dataclass(frozen=True)
class Tariff:
    id: str
    title: str
    credits: int          # лимит генераций (💎) на месяц
    price_rub: int        # цена в рублях за месяц
    description: str

    @property
    def price_kopecks(self) -> int:
        """Telegram Payments принимает сумму в копейках."""
        return self.price_rub * 100


# Кристаллы 💎: стандартная картинка = 5💎, премиум = 25💎, видео = 60💎,
# чат с Grok — безлимит. Себестоимость 1💎 ≈ 1,6₽ → маржа ~40–80%.
TARIFFS: dict[str, Tariff] = {
    "start": Tariff(
        id="start",
        title="⭐ Базовый",
        credits=100,
        price_rub=299,
        description="100 кристаллов в месяц — ~20 картинок",
    ),
    "standard": Tariff(
        id="standard",
        title="🔥 Продвинутый",
        credits=250,
        price_rub=690,
        description="250 кристаллов в месяц — ~50 картинок",
    ),
    "premium": Tariff(
        id="premium",
        title="⚡ Премиум",
        credits=1100,
        price_rub=2990,
        description="1100 кристаллов в месяц — ~220 картинок",
    ),
}


def get_tariff(tariff_id: str) -> Tariff | None:
    return TARIFFS.get(tariff_id)
