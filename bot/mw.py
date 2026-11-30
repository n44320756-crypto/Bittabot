from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery

from . import config, db

PAUSE_TEXT = "🛠 Botda texnik ishlar olib borilmoqda. Birozdan so'ng qayta urinib ko'ring."


class Guard(BaseMiddleware):
    """Bloklangan foydalanuvchilarni to'xtatadi va texnik tanaffusni qo'llaydi (adminlarga ta'sir qilmaydi)."""

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user and user.id not in config.ADMIN_IDS:
            if user.id in db.BANNED:
                return None
            if db.flag("maintenance"):
                try:
                    if isinstance(event, CallbackQuery):
                        await event.answer(PAUSE_TEXT, show_alert=True)
                    elif isinstance(event, Message) and event.chat.type == "private":
                        await event.answer(PAUSE_TEXT)
                except Exception:
                    pass
                return None
        return await handler(event, data)
