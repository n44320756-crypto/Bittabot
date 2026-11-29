import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from . import config, db
from .h_main import r as main_r
from .h_auction import r as auction_r, watcher
from .h_clan import r as clan_r
from .h_market import r as market_r
from .h_games import r as games_r


async def run():
    logging.basicConfig(level=logging.INFO)
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN o'rnatilmagan")
    await db.connect()
    bot = Bot(config.BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    # Menyu tugmalari har qanday holatda ishlashi uchun avval asosiy routerlar
    dp.include_routers(auction_r, clan_r, market_r, games_r, main_r)
    asyncio.create_task(watcher(bot))
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(run())
