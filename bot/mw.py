import time

from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from . import config, db

PAUSE_TEXT = "🛠 Botda texnik ishlar olib borilmoqda. Birozdan so'ng qayta urinib ko'ring."
SUB_TEXT = "📢 Botdan foydalanish uchun quyidagi kanallarga a'zo bo'ling, so'ng «✅ Tekshirish» tugmasini bosing:"
SUB_TTL = 600          # a'zolik tasdiqlangach shuncha soniya qayta tekshirilmaydi
_SUB_OK = {}           # user_id -> qachongacha tasdiqlangan


def is_member(status: str, is_member_flag=None) -> bool:
    """Telegram a'zolik holati kanalga a'zo ekanini bildiradimi."""
    if status in ("creator", "administrator", "member"):
        return True
    return status == "restricted" and bool(is_member_flag)


async def missing_channels(bot, uid: int, force=False) -> list:
    """Foydalanuvchi a'zo bo'lmagan majburiy kanallar. Tekshirib bo'lmasa (bot kanalda admin emas) — a'zo deb hisoblanadi."""
    if not db.CHANNELS:
        return []
    if not force and _SUB_OK.get(uid, 0) > time.time():
        return []
    missing = []
    for ch in db.CHANNELS:
        try:
            cm = await bot.get_chat_member(ch["chat_id"], uid)
            if not is_member(cm.status, getattr(cm, "is_member", None)):
                missing.append(ch)
        except Exception:
            continue
    if not missing:
        _SUB_OK[uid] = time.time() + SUB_TTL
    return missing


def sub_kb(channels):
    rows = [[InlineKeyboardButton(text=f"📢 {c['title'] or 'Kanal'}", url=c["url"])] for c in channels if c.get("url")]
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="subchk")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


class Guard(BaseMiddleware):
    """Bloklangan foydalanuvchilarni to'xtatadi, texnik tanaffus va majburiy obunani qo'llaydi (adminlarga ta'sir qilmaydi)."""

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
            if db.CHANNELS and await self._blocked_by_sub(event, data, user):
                return None
        return await handler(event, data)

    async def _blocked_by_sub(self, event, data, user) -> bool:
        bot = data.get("bot")
        is_cb = isinstance(event, CallbackQuery)
        msg = event.message if is_cb else event
        if not bot or not msg or msg.chat.type != "private":
            return False
        if isinstance(event, Message):
            # to'lov xabari va /start (ro'yxatdan o'tish, referal) doim o'tadi
            if event.successful_payment or (event.text or "").startswith("/start"):
                return False
        recheck = is_cb and event.data == "subchk"
        missing = await missing_channels(bot, user.id, force=recheck)
        try:
            if recheck:
                if missing:
                    await event.answer("❗ Hali barcha kanallarga a'zo bo'lmadingiz.", show_alert=True)
                else:
                    await event.answer("✅ Rahmat! Endi botdan foydalanishingiz mumkin.", show_alert=True)
                    await msg.delete()
                return True
            if missing:
                if is_cb:
                    await event.answer()
                await msg.answer(SUB_TEXT, reply_markup=sub_kb(missing))
        except Exception:
            pass
        return bool(missing)
