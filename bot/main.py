"""Точка входа. Запуск из корня проекта:  python -m bot.main"""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault, MenuButtonCommands

from bot.config import load_config
from bot.db import LeadStore
from bot.handlers import router

USER_COMMANDS = [
    BotCommand(command="start", description="Главное меню"),
    BotCommand(command="catalog", description="Каталог услуг"),
    BotCommand(command="faq", description="Частые вопросы"),
    BotCommand(command="contact", description="Связаться"),
]
ADMIN_COMMANDS = USER_COMMANDS + [
    BotCommand(command="leads", description="Последние заявки"),
    BotCommand(command="lead", description="Заявка по номеру"),
    BotCommand(command="stats", description="Статистика"),
    BotCommand(command="export", description="Выгрузить заявки в CSV"),
]


async def setup_bot_menu(bot: Bot, admin_ids) -> None:
    await bot.set_my_commands(USER_COMMANDS, scope=BotCommandScopeDefault())
    # Кнопка «Меню» показывает команды, а не мини-приложение:
    # из кнопки меню sendData не работает, поэтому каталог открываем кнопкой клавиатуры.
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    for admin_id in admin_ids:
        try:
            await bot.set_my_commands(ADMIN_COMMANDS, scope=BotCommandScopeChat(chat_id=admin_id))
        except TelegramAPIError:
            logging.warning("Админ %s ещё не написал боту /start — команды админа появятся позже", admin_id)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config()

    store = LeadStore(config.db_path)
    await store.init()

    bot = Bot(config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    # config и store автоматически попадают в хендлеры по имени аргумента
    dp = Dispatcher(config=config, store=store)
    dp.include_router(router)

    me = await bot.get_me()
    logging.info("Бот @%s запущен. Мини-приложение: %s", me.username, config.webapp_url)

    await setup_bot_menu(bot, config.admin_ids)
    await bot.delete_webhook(drop_pending_updates=True)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit) as exc:
        if isinstance(exc, SystemExit) and exc.code not in (None, 0):
            raise
