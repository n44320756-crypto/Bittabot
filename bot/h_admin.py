"""Bot ichidagi tezkor admin menyusi (/admin) va guruhlarni kuzatish."""
import asyncio
from html import escape
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (Message, CallbackQuery, ChatMemberUpdated, InlineKeyboardMarkup,
                           InlineKeyboardButton, WebAppInfo)

from . import db, kb, config, services
from .services import fmt

chat_r = Router()   # hamma uchun: bot guruhga qo'shilganda/chiqarilganda
r = Router()        # faqat adminlar, faqat shaxsiy chatda
r.message.filter(F.from_user.id.in_(config.ADMIN_IDS), F.chat.type == "private")
r.callback_query.filter(F.from_user.id.in_(config.ADMIN_IDS))

BACK = [("↩️ Admin menyu", "adm:home")]
TOGGLES = [("fee_win", "Yutuqdan"), ("fee_withdraw", "Yechishdan"), ("fee_transfer", "O'tkazmadan"),
           ("fee_deposit", "To'ldirishdan"), ("maintenance", "🛠 Texnik tanaffus"), ("auto_withdraw_off", "⏸ Avto-yechish o'chiq"), ("shop_off", "🛍 Do'kon yopiq")]


class A(StatesGroup):
    user_id = State()
    bal = State()
    msg = State()
    promo = State()
    bc = State()
    chat_msg = State()
    rate = State()
    min_wd = State()
    ach = State()
    new_admin = State()


# ---------------- guruhlarni kuzatish ----------------
@chat_r.my_chat_member()
async def on_my_chat_member(e: ChatMemberUpdated, bot: Bot):
    if e.chat.type not in ("group", "supergroup", "channel"):
        return
    status = e.new_chat_member.status
    active = status in ("member", "administrator")
    row = await db.one("SELECT blocked FROM chats WHERE id=?", e.chat.id)
    if active and row and row["blocked"]:
        try:
            await bot.leave_chat(e.chat.id)
        except Exception:
            pass
        return
    members = 0
    if active:
        try:
            members = await bot.get_chat_member_count(e.chat.id)
        except Exception:
            pass
    await db.execute(
        "INSERT INTO chats (id, title, type, username, members, active, is_admin, added_by, added_at) VALUES (?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT (id) DO UPDATE SET title=excluded.title, type=excluded.type, username=excluded.username, "
        "members=excluded.members, active=excluded.active, is_admin=excluded.is_admin",
        e.chat.id, e.chat.title or "", e.chat.type, e.chat.username, members, 1 if active else 0,
        1 if status == "administrator" else 0, e.from_user.id if e.from_user else None, db.now())


# ---------------- menyu ----------------
def menu_kb():
    rows = [[InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in [
        [("📊 Statistika", "adm:stats"), ("📤 Yechishlar", "adm:wd")],
        [("👤 Foydalanuvchi", "adm:user"), ("👥 Guruhlar", "adm:chats:0")],
        [("⚔️ Klanlar", "adm:clans"), ("🎟 Promokod", "adm:promo")],
        [("📢 Xabar yuborish", "adm:bc"), ("⚙️ Sozlamalar", "adm:set")],
        [("📣 Auksion kanallari", "adm:ach"), ("👮 Adminlar", "adm:admins")],
    ]]
    if config.PANEL_URL:
        rows.append([InlineKeyboardButton(text="💳 To‘lovlar", web_app=WebAppInfo(url=config.PANEL_URL.rstrip("/") + "/app/admin?tab=pay"))])
        rows.append([InlineKeyboardButton(text="🛍 Do‘kon boshqaruvi", web_app=WebAppInfo(url=config.PANEL_URL.rstrip("/") + "/app/admin"))])
        rows.insert(0, [InlineKeyboardButton(text="🖥 To'liq admin panel", web_app=WebAppInfo(url=config.PANEL_URL.rstrip("/") + "/app/admin"))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


MENU_TEXT = "👑 <b>Admin panel</b>\n\nKerakli bo'limni tanlang:"


@r.message(Command("admin"))
async def admin(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(MENU_TEXT, reply_markup=menu_kb(), parse_mode="HTML")


@r.callback_query(F.data == "adm:home")
async def home(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text(MENU_TEXT, reply_markup=menu_kb(), parse_mode="HTML")


@r.callback_query(F.data == "adm:stats")
async def stats(c: CallbackQuery):
    s = await services.stats()
    src = {"win": "Yutuq", "auction": "Auksion", "withdraw": "Yechish", "transfer": "O'tkazma", "deposit": "To'ldirish"}
    by = "\n".join(f"   • {src.get(x['source'], x['source'])}: {fmt(x['total'])}⭐" for x in s["fee_by_source"]) or "   • hali yo'q"
    await c.message.edit_text(
        f"📊 <b>Statistika</b>\n\n👥 Foydalanuvchilar: {s['users']} (bugun +{s['users_today']}, bloklangan {s['banned']})\n"
        f"👥 Guruhlar: {s['chats']} · ⚔️ Klanlar: {s['clans']}\n\n"
        f"💳 Jami kiritilgan: {fmt(s['invest'])}⭐\n💸 Jami yechilgan: {fmt(s['withdrawn'])}⭐\n"
        f"🎮 O'yin balanslarida: {fmt(s['game_bal'])}⭐\n📤 Yechish balanslarida: {fmt(s['withdraw_bal'])}⭐\n"
        f"⏳ Kutilayotgan so'rovlar: {s['pending_count']} ta ({fmt(s['pending_sum'])}⭐)\n\n"
        f"💰 <b>Sizning ulushingiz ({s['fee_rate'] * 100:.0f}%)</b>\nJami: {fmt(s['fee_total'])}⭐ · 24 soatda: {fmt(s['fee_today'])}⭐\n{by}",
        reply_markup=kb.inline([[("🔄 Yangilash", "adm:stats")], BACK]), parse_mode="HTML")


# ---------------- yechish so'rovlari ----------------
WD_TITLE = "📤 Kutilayotgan yechish so'rovlari"


async def wd_view():
    rows = await db.fetch("SELECT w.*, u.name FROM withdrawals w LEFT JOIN users u ON u.id=w.user_id WHERE w.status='pending' ORDER BY w.id LIMIT 10")
    if not rows:
        return f"{WD_TITLE}\n\n✅ Kutilayotgan so'rov yo'q.", kb.inline([BACK])
    lines, btns = [], []
    for w in rows:
        fee = w.get("fee") or 0
        lines.append(f"#{w['id']} · {w['name'] or w['user_id']} ({w['user_id']})\n   {fmt(w['amount'])}⭐ → to'lanadi {fmt(w['amount'] - fee)}⭐")
        btns.append([(f"✅ #{w['id']} to'landi", f"wdok:{w['id']}"), (f"❌ #{w['id']} rad", f"wdno:{w['id']}")])
    return f"{WD_TITLE}\n\n" + "\n".join(lines), kb.inline(btns + [BACK])


@r.callback_query(F.data == "adm:wd")
async def wd_list(c: CallbackQuery):
    text, markup = await wd_view()
    await c.message.edit_text(text, reply_markup=markup)


@r.callback_query(F.data.startswith("wdok:") | F.data.startswith("wdno:"))
async def wd_decide(c: CallbackQuery, bot: Bot):
    ok = c.data.startswith("wdok:")
    w = await services.decide_withdrawal(bot, int(c.data[5:]), ok)
    if not w:
        await c.answer("Allaqachon ko'rib chiqilgan")
    else:
        await c.answer("✅ To'landi" if ok else "❌ Rad etildi")
    if (c.message.text or "").startswith(WD_TITLE):
        text, markup = await wd_view()
        try:
            await c.message.edit_text(text, reply_markup=markup)
        except Exception:
            pass
    elif w:
        await c.message.edit_text(c.message.text + ("\n\n✅ To'landi" if ok else "\n\n❌ Rad etildi"))


# ---------------- foydalanuvchi ----------------
async def user_card(uid):
    u = await db.get_user(uid)
    if not u:
        return None, None
    refs = await db.val("SELECT COUNT(*) AS c FROM users WHERE ref1=?", uid)
    banned = bool(u.get("banned"))
    text = (f"👤 <b>{u['name']}</b>\n🆔 <code>{uid}</code>{'  🚫 BLOKLANGAN' if banned else ''}\n\n"
            f"⭐ O'yin: {fmt(u['game_bal'])}\n⭐ Yechish: {fmt(u['withdraw_bal'])}\n💎 MultiStars: {fmt(u['multistars'])}\n"
            f"💳 Kiritgan: {fmt(u['invest'])} · 💸 Yechgan: {fmt(u['withdrawn'])}\n🏆 Daromad: {fmt(u['profit'])} · 👥 Referallar: {refs}")
    markup = kb.inline([
        [("➕ O'yin balansi", f"adm:bal:game:{uid}"), ("➕ Yechish balansi", f"adm:bal:withdraw:{uid}")],
        [("💎 MultiStars", f"adm:bal:ms:{uid}"), ("✉️ Xabar yozish", f"adm:msg:{uid}")],
        [("✅ Blokdan chiqarish" if banned else "🚫 Bloklash", f"adm:ban:{uid}")],
        BACK])
    return text, markup


@r.callback_query(F.data == "adm:user")
async def user_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.user_id)
    await c.message.answer("👤 Foydalanuvchi ID raqamini yozing:", reply_markup=kb.CANCEL)
    await c.answer()


@r.message(A.user_id)
async def user_show(m: Message, state: FSMContext):
    text, markup = await user_card(int(m.text)) if (m.text or "").isdigit() else (None, None)
    if not text:
        return await m.answer("❌ Topilmadi. ID ni qayta yozing.", reply_markup=kb.CANCEL)
    await state.clear()
    await m.answer(text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:bal:"))
async def bal_ask(c: CallbackQuery, state: FSMContext):
    _, _, kind, uid = c.data.split(":")
    await state.set_state(A.bal)
    await state.update_data(kind=kind, uid=int(uid))
    await c.message.answer("💰 Miqdorni yozing. Ayirish uchun minus bilan (masalan: -50):", reply_markup=kb.CANCEL)
    await c.answer()


@r.message(A.bal)
async def bal_apply(m: Message, state: FSMContext, bot: Bot):
    try:
        amount = float((m.text or "").replace(",", "."))
        assert amount != 0 and abs(amount) <= 10_000_000
    except Exception:
        return await m.answer("❗ Son yozing (masalan: 100 yoki -50).", reply_markup=kb.CANCEL)
    d = await state.get_data()
    await state.clear()
    await services.adjust_balance(bot, d["uid"], d["kind"], amount)
    text, markup = await user_card(d["uid"])
    await m.answer("✅ Bajarildi\n\n" + text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:ban:"))
async def ban_toggle(c: CallbackQuery):
    uid = int(c.data.split(":")[2])
    if uid in config.ADMIN_IDS:
        return await c.answer("Adminni bloklab bo'lmaydi", show_alert=True)
    u = await db.get_user(uid)
    await db.set_banned(uid, not u.get("banned"))
    text, markup = await user_card(uid)
    await c.message.edit_text(text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:msg:"))
async def msg_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.msg)
    await state.update_data(uid=int(c.data.split(":")[2]))
    await c.message.answer("✉️ Xabar matnini yozing:", reply_markup=kb.CANCEL)
    await c.answer()


@r.message(A.msg)
async def msg_send(m: Message, state: FSMContext):
    d = await state.get_data()
    await state.clear()
    try:
        await m.copy_to(d["uid"])
        await m.answer("✅ Yuborildi")
    except Exception:
        await m.answer("❌ Yuborib bo'lmadi (foydalanuvchi botni to'xtatgan bo'lishi mumkin).")


# ---------------- guruhlar ----------------
@r.callback_query(F.data.startswith("adm:chats:"))
async def chats(c: CallbackQuery):
    page = int(c.data.split(":")[2])
    total = await db.val("SELECT COUNT(*) AS c FROM chats")
    rows = await db.fetch(f"SELECT * FROM chats ORDER BY active DESC, members DESC LIMIT 8 OFFSET {page * 8}")
    btns = [[(f"{'🟢' if x['active'] else ('🚫' if x['blocked'] else '⚪️')} {x['title'][:28]} · {x['members']}", f"adm:chat:{x['id']}")] for x in rows]
    nav = []
    if page > 0:
        nav.append(("⬅️", f"adm:chats:{page - 1}"))
    if (page + 1) * 8 < total:
        nav.append(("➡️", f"adm:chats:{page + 1}"))
    if nav:
        btns.append(nav)
    text = (f"👥 <b>Guruh va kanallar</b> — {total} ta\n🟢 bot ichida · ⚪️ chiqqan · 🚫 bloklangan" if total else
            "👥 <b>Guruhlar</b>\n\nBot hali hech bir guruhga qo'shilmagan. Guruhga qo'shilishi bilan shu yerda paydo bo'ladi.")
    await c.message.edit_text(text, reply_markup=kb.inline(btns + [BACK]), parse_mode="HTML")


async def chat_card(cid):
    x = await db.one("SELECT * FROM chats WHERE id=?", cid)
    if not x:
        return "❌ Topilmadi", kb.inline([BACK])
    state = "🚫 Bloklangan" if x["blocked"] else ("🟢 Bot ichida" + (" (admin)" if x["is_admin"] else "") if x["active"] else "⚪️ Bot chiqqan")
    text = (f"👥 <b>{x['title']}</b>\n🆔 <code>{cid}</code>" + (f"\n🔗 @{x['username']}" if x["username"] else "") +
            f"\n📌 Turi: {x['type']}\n👤 A'zolar: {x['members']}\n{state}")
    rows = []
    if x["active"]:
        rows.append([("✉️ Xabar yuborish", f"adm:cmsg:{cid}"), ("🚪 Chiqish", f"adm:cleave:{cid}")])
    rows.append([("✅ Blokdan chiqarish" if x["blocked"] else "🚫 Bloklash (qayta qo'shib bo'lmaydi)", f"adm:cblock:{cid}")])
    rows.append([("↩️ Guruhlar", "adm:chats:0")])
    return text, kb.inline(rows)


@r.callback_query(F.data.startswith("adm:chat:"))
async def chat_show(c: CallbackQuery):
    text, markup = await chat_card(int(c.data.split(":")[2]))
    await c.message.edit_text(text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:cleave:") | F.data.startswith("adm:cblock:"))
async def chat_leave(c: CallbackQuery, bot: Bot):
    _, action, cid = c.data.split(":")
    cid = int(cid)
    x = await db.one("SELECT * FROM chats WHERE id=?", cid)
    if not x:
        return await c.answer("Topilmadi")
    if action == "cblock" and x["blocked"]:
        await db.execute("UPDATE chats SET blocked=0 WHERE id=?", cid)
    else:
        if action == "cblock":
            await db.execute("UPDATE chats SET blocked=1 WHERE id=?", cid)
        try:
            await bot.leave_chat(cid)
        except Exception:
            pass
        await db.execute("UPDATE chats SET active=0 WHERE id=?", cid)
    text, markup = await chat_card(cid)
    await c.message.edit_text(text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:cmsg:"))
async def chat_msg_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.chat_msg)
    await state.update_data(cid=int(c.data.split(":")[2]))
    await c.message.answer("✉️ Guruhga yuboriladigan xabarni yozing (rasm/video ham bo'ladi):", reply_markup=kb.CANCEL)
    await c.answer()


@r.message(A.chat_msg)
async def chat_msg_send(m: Message, state: FSMContext):
    d = await state.get_data()
    await state.clear()
    try:
        await m.copy_to(d["cid"])
        await m.answer("✅ Guruhga yuborildi")
    except Exception:
        await m.answer("❌ Yuborib bo'lmadi (botda yozish huquqi yo'q bo'lishi mumkin).")


# ---------------- klanlar ----------------
@r.callback_query(F.data == "adm:clans")
async def clans(c: CallbackQuery):
    rows = await db.fetch("SELECT c.id, c.name, (SELECT COUNT(*) FROM users u WHERE u.clan_id=c.id) AS members FROM clans c ORDER BY members DESC LIMIT 15")
    total = await db.val("SELECT COUNT(*) AS c FROM clans")
    btns = [[(f"🗑 {x['name'][:24]} · {x['members']} a'zo", f"adm:cdel:{x['id']}")] for x in rows]
    await c.message.edit_text(f"⚔️ <b>Klanlar</b> — {total} ta\n\nO'chirish uchun klanni bosing." if total else "⚔️ Hali klanlar yo'q.",
                              reply_markup=kb.inline(btns + [BACK]), parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:cdel:"))
async def clan_del(c: CallbackQuery):
    cid = int(c.data.split(":")[2])
    x = await db.one("SELECT name FROM clans WHERE id=?", cid)
    if not x:
        return await c.answer("Topilmadi")
    await c.message.edit_text(f"⚠️ «{x['name']}» klani o'chirilsinmi? A'zolar klansiz qoladi.",
                              reply_markup=kb.inline([[("🗑 Ha, o'chirish", f"adm:cdelok:{cid}"), ("↩️ Yo'q", "adm:clans")]]))


@r.callback_query(F.data.startswith("adm:cdelok:"))
async def clan_del_ok(c: CallbackQuery):
    await services.delete_clan(int(c.data.split(":")[2]))
    await c.answer("🗑 O'chirildi")
    await clans(c)


# ---------------- promokod ----------------
@r.callback_query(F.data == "adm:promo")
async def promo_ask(c: CallbackQuery, state: FSMContext):
    rows = await db.fetch("SELECT * FROM promos WHERE uses_left>0 ORDER BY code LIMIT 15")
    cur = "\n".join(f"• <code>{p['code']}</code> — {fmt(p['amount'])}⭐ × {p['uses_left']}" for p in rows) or "yo'q"
    await state.set_state(A.promo)
    await c.message.answer(f"🎟 <b>Faol promokodlar:</b>\n{cur}\n\nYangisini yaratish uchun yozing:\n<code>KOD miqdor soni</code>\nMasalan: <code>BONUS50 50 100</code>",
                           reply_markup=kb.CANCEL, parse_mode="HTML")
    await c.answer()


@r.message(A.promo)
async def promo_make(m: Message, state: FSMContext):
    try:
        code, amount, uses = (m.text or "").split()
        assert float(amount) > 0 and int(uses) > 0
        await db.execute("INSERT INTO promos (code, amount, uses_left) VALUES (?,?,?)", code, float(amount), int(uses))
    except Exception:
        return await m.answer("❗ Format: KOD miqdor soni (kod takrorlanmasin).", reply_markup=kb.CANCEL)
    await state.clear()
    await m.answer(f"✅ Promokod {code} yaratildi: {amount}⭐ × {uses} marta")


# ---------------- xabar yuborish ----------------
@r.callback_query(F.data == "adm:bc")
async def bc_pick(c: CallbackQuery):
    users = len(await services.target_ids("users"))
    chats_n = len(await services.target_ids("chats"))
    await c.message.edit_text("📢 <b>Xabar yuborish</b>\n\nKimlarga yuboramiz?",
                              reply_markup=kb.inline([[(f"👤 Foydalanuvchilarga ({users})", "adm:bct:users")],
                                                      [(f"👥 Guruhlarga ({chats_n})", "adm:bct:chats")], BACK]), parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:bct:"))
async def bc_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.bc)
    await state.update_data(target=c.data.split(":")[2])
    await c.message.answer("📢 Yuboriladigan xabarni yozing (matn, rasm, video — hammasi bo'ladi):", reply_markup=kb.CANCEL)
    await c.answer()


@r.message(A.bc)
async def bc_send(m: Message, state: FSMContext, bot: Bot):
    d = await state.get_data()
    await state.clear()
    if services.BROADCAST["running"]:
        return await m.answer("⏳ Avvalgi yuborish hali tugamadi.")

    async def run():
        sent = await services.broadcast(bot, d["target"], message=m)
        await m.answer(f"✅ Yuborildi: {sent} ta. Yetib bormadi: {services.BROADCAST['failed']} ta.")
    asyncio.create_task(run())
    await m.answer("⏳ Yuborilmoqda... Tugagach xabar beraman.")


# ---------------- sozlamalar ----------------
def set_view():
    rows = [[(f"💰 Ulush: {db.num('fee_rate') * 100:g}%", "adm:rate"), (f"📤 Min. yechish: {int(db.num('min_withdraw'))}⭐", "adm:minwd")]]
    rows += [[(f"{'✅' if db.flag(k) else '❌'} {label}", f"adm:tg:{k}")] for k, label in TOGGLES]
    return ("⚙️ <b>Sozlamalar</b>\n\nUlush qayerdan olinishini ✅/❌ bilan yoqing yoki o'chiring.\n"
            "Texnik tanaffus yoqilsa, bot faqat adminlarga javob beradi."), kb.inline(rows + [BACK])


@r.callback_query(F.data == "adm:set")
async def settings(c: CallbackQuery):
    text, markup = set_view()
    await c.message.edit_text(text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:tg:"))
async def toggle(c: CallbackQuery):
    k = c.data.split(":")[2]
    if k not in db.DEFAULTS:
        return await c.answer()
    await db.set_setting(k, "0" if db.flag(k) else "1")
    await settings(c)


@r.callback_query(F.data.in_({"adm:rate", "adm:minwd"}))
async def num_ask(c: CallbackQuery, state: FSMContext):
    rate = c.data == "adm:rate"
    await state.set_state(A.rate if rate else A.min_wd)
    await c.message.answer("💰 Ulush foizini yozing (0 dan 50 gacha, masalan: 15):" if rate else "📤 Minimal yechish miqdorini yozing (masalan: 50):",
                           reply_markup=kb.CANCEL)
    await c.answer()


@r.message(A.rate)
async def rate_set(m: Message, state: FSMContext):
    try:
        p = float((m.text or "").replace(",", ".").replace("%", ""))
        assert 0 <= p <= 50
    except Exception:
        return await m.answer("❗ 0 dan 50 gacha son yozing.", reply_markup=kb.CANCEL)
    await state.clear()
    await db.set_setting("fee_rate", round(p / 100, 4))
    text, markup = set_view()
    await m.answer(text, reply_markup=markup, parse_mode="HTML")


@r.message(A.min_wd)
async def min_wd_set(m: Message, state: FSMContext):
    if not (m.text or "").isdigit() or int(m.text) < 1:
        return await m.answer("❗ 1 dan katta butun son yozing.", reply_markup=kb.CANCEL)
    await state.clear()
    await db.set_setting("min_withdraw", int(m.text))
    text, markup = set_view()
    await m.answer(text, reply_markup=markup, parse_mode="HTML")


# ---------------- auksion kanallari ----------------
def ach_view():
    rows = [[(f"🗑 {c['title'] or c['chat_id']}", f"adm:achdel:{c['chat_id']}")] for c in db.AUCTION_CHANNELS]
    rows += [[("➕ Kanal qo'shish", "adm:achadd")], BACK]
    lst = "\n".join(f"• {escape(c['title'] or '')} <code>{c['chat_id']}</code>" for c in db.AUCTION_CHANNELS) or "Hozircha kanal yo'q."
    return ("📣 <b>Auksion kanallari</b>\n\nAuksion garovlari va g'oliblar shu kanallarga e'lon qilinadi.\n\n"
            f"{lst}\n\nO'chirish uchun kanal tugmasini bosing."), kb.inline(rows)


@r.callback_query(F.data == "adm:ach")
async def ach(c: CallbackQuery, state: FSMContext):
    await state.clear()
    text, markup = ach_view()
    await c.message.edit_text(text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data == "adm:achadd")
async def ach_add_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.ach)
    await c.message.answer("📣 Kanalning @username ini yoki ID sini (-100...) yozing, yoki kanaldan xabarni shu yerga forward qiling.\n\n"
                           "❗ Avval botni kanalga <b>admin</b> qilib qo'shing.", reply_markup=kb.CANCEL, parse_mode="HTML")
    await c.answer()


@r.message(A.ach)
async def ach_add(m: Message, state: FSMContext, bot: Bot):
    origin = m.forward_origin
    fc = getattr(origin, "chat", None) or getattr(m, "forward_from_chat", None)
    ref = fc.id if fc else (m.text or "").strip()
    if isinstance(ref, str) and ref.startswith("https://t.me/"):
        ref = "@" + ref.split("/")[3]
    if isinstance(ref, str) and ref.lstrip("-").isdigit():
        ref = int(ref)
    try:
        chat = await bot.get_chat(ref)
        me = await bot.get_chat_member(chat.id, (await bot.get_me()).id)
    except Exception:
        return await m.answer("❌ Kanal topilmadi yoki bot unga qo'shilmagan. Qayta urinib ko'ring.", reply_markup=kb.CANCEL)
    if chat.type != "channel":
        return await m.answer("❌ Faqat kanal qo‘shish mumkin.", reply_markup=kb.CANCEL)
    if me.status not in ("administrator", "creator") or getattr(me, "can_post_messages", True) is False:
        return await m.answer("❌ Bot bu kanalda admin emas. Botni admin qiling va qayta yuboring.", reply_markup=kb.CANCEL)
    await state.clear()
    await db.execute("INSERT INTO auction_channels (chat_id, title, added_at) VALUES (?,?,?) ON CONFLICT (chat_id) DO UPDATE SET title=excluded.title",
                     str(chat.id), chat.title or "", db.now())
    await db.load_auction_channels()
    text, markup = ach_view()
    await m.answer(f"✅ «{escape(chat.title or '')}» qo'shildi.\n\n" + text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:achdel:"))
async def ach_del(c: CallbackQuery, state: FSMContext):
    cid = c.data.split(":", 2)[2]
    if cid == config.AUCTION_CHANNEL_ID:
        return await c.answer("Bu kanal server sozlamasida (AUCTION_CHANNEL_ID) berilgan.", show_alert=True)
    await db.execute("DELETE FROM auction_channels WHERE chat_id=?", cid)
    await db.load_auction_channels()
    await c.answer("🗑 O'chirildi")
    await ach(c, state)


# ---------------- adminlar ----------------
async def admins_view():
    rows, lines = [], []
    for uid in sorted(config.ADMIN_IDS):
        u = await db.get_user(uid)
        name = escape(u["name"] or str(uid)) if u else str(uid)
        if uid in config.OWNER_IDS:
            lines.append(f"👑 {name} <code>{uid}</code> (asosiy)")
        else:
            lines.append(f"👮 {name} <code>{uid}</code>")
            rows.append([(f"🗑 {name}", f"adm:adel:{uid}")])
    rows += [[("➕ Admin qo'shish", "adm:aadd")], BACK]
    return ("👮 <b>Adminlar</b>\n\nQo'shilgan admin botni to'liq boshqara oladi (admin panel ham).\n\n"
            + "\n".join(lines)), kb.inline(rows)


@r.callback_query(F.data == "adm:admins")
async def admins(c: CallbackQuery, state: FSMContext):
    await state.clear()
    text, markup = await admins_view()
    await c.message.edit_text(text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data == "adm:aadd")
async def admin_add_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.new_admin)
    await c.message.answer("👮 Yangi adminning Telegram ID sini yozing yoki uning xabarini forward qiling.\n"
                           "(U avval botga /start bosgan bo'lishi kerak.)", reply_markup=kb.CANCEL)
    await c.answer()


@r.message(A.new_admin)
async def admin_add(m: Message, state: FSMContext, bot: Bot):
    ff = getattr(m.forward_origin, "sender_user", None) or getattr(m, "forward_from", None)
    uid = ff.id if ff else (int(m.text.strip()) if (m.text or "").strip().isdigit() else None)
    if not uid:
        return await m.answer("❗ Raqamli ID yozing (masalan: 123456789).", reply_markup=kb.CANCEL)
    await state.clear()
    await db.execute("INSERT INTO admins (id, added_by, added_at) VALUES (?,?,?) ON CONFLICT (id) DO NOTHING", uid, m.from_user.id, db.now())
    await db.load_admins()
    try:
        await bot.send_message(uid, "👑 Siz botga admin qilib tayinlandingiz! /admin buyrug'ini bosing.")
    except Exception:
        pass
    text, markup = await admins_view()
    await m.answer(f"✅ <code>{uid}</code> admin qilindi.\n\n" + text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data.startswith("adm:adel:"))
async def admin_del(c: CallbackQuery, state: FSMContext):
    uid = int(c.data.split(":")[2])
    if uid in config.OWNER_IDS:
        return await c.answer("Asosiy adminni o'chirib bo'lmaydi.", show_alert=True)
    await db.execute("DELETE FROM admins WHERE id=?", uid)
    await db.load_admins()
    await c.answer("🗑 Adminlikdan olindi")
    await admins(c, state)
