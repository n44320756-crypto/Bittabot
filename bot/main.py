import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import MenuButtonCommands
from aiohttp import web

from . import config, db, health
from .mw import Guard
from .h_admin import r as admin_r, chat_r
from .h_main import r as main_r
from .h_auction import r as auction_r, watcher
from .h_clan import r as clan_r
from .h_market import r as market_r
from .h_games import r as games_r
from .h_pvp import r as pvp_r
from .h_shop import r as shop_r


async def start_health():
    """Railway uchun holat tekshiruvi; bot mustaqil ishlaydi."""
    try:
        runner = web.AppRunner(health.build())
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", config.PORT).start()
        logging.info("Holat tekshiruvi %s portda ishlamoqda", config.PORT)
    except Exception as e:
        logging.error("Holat tekshiruvi ishga tushmadi: %s", e)


async def reset_chat_menu(bot: Bot):
    """Remove the previously saved Telegram web-app menu button."""
    try:
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    except Exception:
        logging.exception("Telegram menyusini tiklab bo‘lmadi")


async def run():
    logging.basicConfig(level=logging.INFO)
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN o'rnatilmagan")
    await db.connect()
    from aiogram.client.session.aiohttp import AiohttpSession
    bot = Bot(config.BOT_TOKEN, session=AiohttpSession(timeout=30))
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(Guard())
    dp.callback_query.outer_middleware(Guard())
    # Admin routeri birinchi; menyu tugmalari har qanday holatda ishlashi uchun asosiy routerlar ketidan
    dp.include_routers(chat_r, admin_r, auction_r, clan_r, market_r, shop_r, pvp_r, games_r, main_r)
    asyncio.create_task(watcher(bot))
    await start_health()
    await reset_chat_menu(bot)
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot, handle_as_tasks=True, polling_timeout=30,
                           allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(run())
