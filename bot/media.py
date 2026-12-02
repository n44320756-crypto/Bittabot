"""Bot menyulari uchun banner-rasmlar (bot/webapp/img/*.jpg). Rasm va matn BITTA xabarda (caption) yuboriladi."""
from pathlib import Path

from aiogram.types import FSInputFile, Message

from . import db

IMG = Path(__file__).resolve().parent / "webapp" / "img"
_IDS = {}   # nom -> Telegram file_id (bir marta yuklangach qayta yuklanmaydi)
CAPTION_MAX = 1024


async def menu(m: Message, name: str, text: str, **kw):
    """Menyu: rasm + matn + tugmalar bitta xabarda. Rasm bo'lmasa yoki xato bo'lsa — oddiy matn."""
    f = IMG / f"{name}.jpg"
    if (not db.flag("banners_off") and m.chat.type == "private" and len(text) <= CAPTION_MAX
            and (name in _IDS or f.is_file())):
        try:
            msg = await m.answer_photo(_IDS.get(name) or FSInputFile(f), caption=text, **kw)
            _IDS[name] = msg.photo[-1].file_id
            return msg
        except Exception:
            pass
    return await m.answer(text, **kw)


async def edit_menu(m: Message, text: str, **kw):
    """Edit photo captions locally without changing aiogram's Message class."""
    if not m.photo:
        return await m.edit_text(text, **kw)
    kw.pop("disable_web_page_preview", None)
    kw.pop("link_preview_options", None)
    if len(text) <= CAPTION_MAX:
        return await m.edit_caption(caption=text, **kw)
    # Telegram captions are limited. Send first so a failed send keeps the old menu.
    result = await m.answer(text, **kw)
    await m.edit_reply_markup(reply_markup=None)
    return result
