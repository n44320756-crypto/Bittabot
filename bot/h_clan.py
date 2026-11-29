from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery

from . import db, kb, config

r = Router()


class C(StatesGroup):
    name = State()


async def clan_power(cid):
    rows = await db.fetch("SELECT m.level FROM miners m JOIN users u ON u.id=m.user_id WHERE u.clan_id=?", cid)
    return sum(10 * x["level"] for x in rows)


@r.message(F.text == "⚔️ Klan")
async def clan(m: Message, state: FSMContext, bot: Bot):
    from .h_main import ensure_user
    await state.clear()
    u, _ = await ensure_user(m.from_user)
    if u["clan_id"]:
        c = await db.one("SELECT * FROM clans WHERE id=?", u["clan_id"])
        members = await db.val("SELECT COUNT(*) AS c FROM users WHERE clan_id=?", c["id"])
        me = await bot.get_me()
        link = f"https://t.me/{me.username}?start=clan_{c['id']}"
        rows = [[("🏆 Eng kuchli klanlar", "clantop")], [("⚔️ Klanlar jangi", "clanwar")], [("🚪 Klandan chiqish", "clanleave")]]
        return await m.answer(f"⚔️ <b>Klan: {c['name']}</b>\n\n⚡ Kuch: {await clan_power(c['id'])} 💎/soat\n👥 A'zolar: {members} ta\n\n"
                              f"🔗 Taklif havolasi:\n{link}", reply_markup=kb.inline(rows), parse_mode="HTML")
    await m.answer("❌ Siz xozircha klanlarga qo'shilmagansiz!\n\n⚔️ Klan bu botimizdagi foydalanuvchilar orasida o'zaro o'tkaziladigan musobaqa "
                   "xisoblanadi, har oyning 5, 15 va 25-kunlari klanlar jangi bo'lib o'tadi, jangda eng ko'p MultiStars daromadiga ega bo'lgan top 5 "
                   "ta klanga belgilangan yutuqlar beriladi!\n\n⚔️ Siz klan yaratishingiz yoki do'stlaringiz yaratgan klanga qo'shilishingiz mumkin, "
                   "buning uchun sizni klan yaratuvchisi taklif qilishi kerak!\n\n"
                   f"⚔️ Klan yaratish narxi - {config.CLAN_PRICE}⭐!",
                   reply_markup=kb.inline([[(f"👑 Klan yaratish [{config.CLAN_PRICE}]", "clannew")], [("🏆 Eng kuchli klanlar", "clantop")],
                                           [("⚔️ Klanlar jangi", "clanwar")]]))


@r.callback_query(F.data == "clannew")
async def clannew(c: CallbackQuery, state: FSMContext):
    u = await db.get_user(c.from_user.id)
    if u["clan_id"]:
        return await c.answer("Siz allaqachon klandasiz", show_alert=True)
    if u["game_bal"] < config.CLAN_PRICE:
        return await c.answer("O'yin balansida klan yaratish uchun yetarli mablag' yo'q!", show_alert=True)
    await state.set_state(C.name)
    await c.message.answer("✏️ Klan nomini yozing:", reply_markup=kb.CANCEL)


@r.message(C.name)
async def clan_name(m: Message, state: FSMContext):
    name = (m.text or "").strip()[:30]
    if len(name) < 2:
        return await m.answer("❗ Nom juda qisqa.")
    if not await db.take(m.from_user.id, "game_bal", config.CLAN_PRICE):
        await state.clear()
        return await m.answer("O'yin balansida klan yaratish uchun yetarli mablag' yo'q!")
    await state.clear()
    cid = await db.val("INSERT INTO clans (name, owner, created_at) VALUES (?,?,?) RETURNING id", name, m.from_user.id, db.now())
    await db.execute("UPDATE users SET clan_id=? WHERE id=?", cid, m.from_user.id)
    await m.answer(f"✅ «{name}» klani yaratildi! Klan bo'limidan taklif havolasini oling.")


async def join_clan(m: Message, cid):
    c = await db.one("SELECT * FROM clans WHERE id=?", cid)
    u = await db.get_user(m.from_user.id)
    if not c:
        return await m.answer("❌ Klan topilmadi.")
    if u["clan_id"]:
        return await m.answer("❗ Siz allaqachon klandasiz.")
    await db.execute("UPDATE users SET clan_id=? WHERE id=?", cid, m.from_user.id)
    await m.answer(f"✅ Siz «{c['name']}» klaniga qo'shildingiz!")


@r.callback_query(F.data == "clanleave")
async def clanleave(c: CallbackQuery):
    u = await db.get_user(c.from_user.id)
    cl = await db.one("SELECT * FROM clans WHERE id=?", u["clan_id"])
    if cl and cl["owner"] == c.from_user.id:
        return await c.answer("Klan yaratuvchisi klandan chiqa olmaydi", show_alert=True)
    await db.execute("UPDATE users SET clan_id=NULL WHERE id=?", c.from_user.id)
    await c.message.edit_text("🚪 Klandan chiqdingiz.")


@r.callback_query(F.data == "clantop")
async def clantop(c: CallbackQuery):
    clans = await db.fetch("SELECT * FROM clans")
    data = []
    for cl in clans:
        n = await db.val("SELECT COUNT(*) AS c FROM users WHERE clan_id=?", cl["id"])
        data.append((await clan_power(cl["id"]), n, cl["name"]))
    data.sort(reverse=True)
    lines = [f"{i}. {name}\n⚡ {p} 💎/soat | 👥 {n} a'zo" for i, (p, n, name) in enumerate(data[:10], 1)] or ["Hozircha klanlar yo'q"]
    await c.message.answer(f"🏆 <b>KLANLAR REYTINGI</b>\nJami klanlar: {len(clans)} ta\n\n" + "\n\n".join(lines) +
                           "\n\n🔥 <i>Klanlar jangi har oyning 5, 15 va 25-kunlarida!</i>", parse_mode="HTML")


@r.callback_query(F.data == "clanwar")
async def clanwar(c: CallbackQuery):
    await c.answer("⚔️ Klanlar jangi har oyning 5, 15 va 25-kunlarida bo'lib o'tadi. Eng kuchli top 5 klan mukofot oladi!", show_alert=True)
