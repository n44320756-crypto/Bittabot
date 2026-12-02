from aiogram import Router, F
from aiogram.types import Message, CallbackQuery

from . import db, kb, config

from .media import edit_menu

r = Router()


def miner_text(lv):
    h = 10 * lv
    return (f"⛏ <b>{lv}-Darajali Mayner</b>\n\n💰 Narxi: {100 * lv}⭐\n\n💎 <b>Daromad:</b>\n⏰ Soatiga: {h} 💎\n📅 Kuniga: {h * 24} 💎\n"
            f"📅 Haftasiga: {h * 168} 💎\n📅 Oyiga: {h * 720} 💎\n🎆 Yiliga: {h * 8760} 💎\n\n💡 <i>Maynerni sotib oling — u siz uchun kecha-yu kunduz MultiStars ishlab topadi!</i>")


async def miner_kb(uid, lv):
    owned = {x["level"] for x in await db.fetch("SELECT level FROM miners WHERE user_id=?", uid)}
    nums = [(("🔵" if i == lv else str(i)), f"mn:{i}") for i in range(1, config.MINER_LEVELS + 1)]
    rows = [nums[:8], nums[8:]]
    if lv in owned:
        rows.append([("✅ Sotib olingan", f"mn:{lv}")])
    elif lv == 1 or (lv - 1) in owned:
        rows.append([(f"➕ Sotib olish {100 * lv}⭐", f"mbuy:{lv}")])
    else:
        rows.append([("↩️ Avval oldingi darajani sotib oling", f"mn:{lv - 1}")])
    return kb.inline(rows)


@r.message(F.text == "🛒 Market")
async def market(m: Message):
    from .h_main import ensure_user
    await ensure_user(m.from_user)
    from .media import menu
    await menu(m, "market", "🛒 <b>MARKET — Maynerlar do'koni</b>\n\n⛏ Bu yerda Mayner sotib olasiz — u siz uchun tinmay MultiStars 💎 ishlab topadi.\n"
                   "💰 Yig'ilgan MultiStarsni Birjada Stars ⭐ ga almashtirasiz!\n\n👇 <i>Quyidan kerakli bo'limni tanlang:</i>",
                   reply_markup=kb.inline([[("⛏ Mayner sotib olish", "mn:1")], [("💎 MultiStarslarni yig'ish", "mcollect")],
                                           [("📋 Maynerlaringiz ro'yhati", "mlist")]]), parse_mode="HTML")


@r.callback_query(F.data.startswith("mn:"))
async def mn(c: CallbackQuery):
    lv = int(c.data[3:])
    try:
        await edit_menu(c.message, miner_text(lv), reply_markup=await miner_kb(c.from_user.id, lv), parse_mode="HTML")
    except Exception:
        await c.answer()


@r.callback_query(F.data.startswith("mbuy:"))
async def mbuy(c: CallbackQuery):
    lv = int(c.data[5:])
    uid = c.from_user.id
    owned = {x["level"] for x in await db.fetch("SELECT level FROM miners WHERE user_id=?", uid)}
    if lv in owned or (lv > 1 and lv - 1 not in owned):
        return await c.answer("Mumkin emas", show_alert=True)
    if not await db.take(uid, "game_bal", 100 * lv):
        return await c.answer(f"❌ O'yin balansingizda {100 * lv}⭐ yo'q. Kabinet orqali to'ldiring.", show_alert=True)
    await db.collect_ms(uid)
    await db.execute("INSERT INTO miners (user_id, level) VALUES (?,?)", uid, lv)
    await c.answer(f"✅ {lv}-darajali mayner sotib olindi!", show_alert=True)
    await c.message.edit_reply_markup(reply_markup=await miner_kb(uid, lv))


@r.callback_query(F.data == "mcollect")
async def mcollect(c: CallbackQuery):
    earned = await db.collect_ms(c.from_user.id)
    u = await db.get_user(c.from_user.id)
    await c.answer(f"💎 +{earned:.2f} MultiStars yig'ildi!\nJami: {u['multistars']:.2f} 💎", show_alert=True)


@r.callback_query(F.data == "mlist")
async def mlist(c: CallbackQuery):
    lv = await db.fetch("SELECT level FROM miners WHERE user_id=? ORDER BY level", c.from_user.id)
    if not lv:
        return await c.answer("Sizda hali mayner yo'q", show_alert=True)
    rate = sum(10 * x["level"] for x in lv)
    await c.message.answer("📋 <b>Maynerlaringiz:</b>\n\n" + "\n".join(f"⛏ {x['level']}-daraja — {10 * x['level']} 💎/soat" for x in lv) +
                           f"\n\n⚡ Jami: {rate} 💎/soat", parse_mode="HTML")
