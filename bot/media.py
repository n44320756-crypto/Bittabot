"""Bot menyulari uchun banner-rasmlar (bot/webapp/img/*.jpg). Sozlamalarda o'chirish mumkin (banners_off)."""
from pathlib import Path

from aiogram.types import FSInputFile, Message

from . import db

IMG = Path(__file__).resolve().parent / "webapp" / "img"
_IDS = {}   # nom -> Telegram file_id (bir marta yuklangach qayta yuklanmaydi)


async def banner(m: Message, name: str):
    """Menyu matnidan oldin rasm yuboradi. Xato bo'lsa jim o'tadi — menyu baribir chiqadi."""
    if db.flag("banners_off") or m.chat.type != "private":
        return
    f = IMG / f"{name}.jpg"
    if name not in _IDS and not f.is_file():
        return
    try:
        msg = await m.answer_photo(_IDS.get(name) or FSInputFile(f))
        _IDS[name] = msg.photo[-1].file_id
    except Exception:
        pass
