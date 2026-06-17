"""Регистрация всех роутеров бота."""
from aiogram import Dispatcher

from . import start, generation, payments, admin


def setup_handlers(dp: Dispatcher) -> None:
    # admin первым — у него свои фильтры по ID
    dp.include_router(admin.router)
    dp.include_router(payments.router)
    dp.include_router(start.router)
    dp.include_router(generation.router)
