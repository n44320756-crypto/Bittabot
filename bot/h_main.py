import secrets
from aiogram import Router, F, Bot
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.utils.formatting import Text

from . import db, kb, config, texts

r = Router()


class S(StatesGroup):
    dep_amount = State()
    wd_amount = State()
    tr_id = State()
    tr_amount = State()
    chk_amount = State()
    promo = State()
    msgadm = State()
    birja = State()
    ad_msg = State()


def fmt(x):
    return f"{x:.2f}"


async def ensure_user(m_user, ref=None):
    u = await db.get_user(m_user.id)
    if u:
        return u, False
    if ref == m_user.id:
        ref = None
    if ref and not await db.get_user(ref):
        ref = None
    await db.execute("INSERT INTO users (id, name, ref1, created_at, ms_collected_at) VALUES (?,?,?,?,?)",
                     m_user.id, m_user.full_name, ref, db.now(), db.now())
    return await db.get_user(m_user.id), True


async def reward_refs(bot: Bot, uid):
    """3 bosqichli referal mukofoti."""
    cur = uid
    for lvl, amount in enumerate(config.REF_REWARDS, 1):
        u = await db.get_user(cur)
        if not u or not u["ref1"]:
            break
        cur = u["ref1"]
        await db.add(cur, "game_bal", amount)
        try:
            await bot.send_message(cur, f"🎉 {lvl}-bosqich referal uchun +{amount}⭐ o'yin balansingizga qo'shildi!")
        except Exception:
            pass


@r.message(CommandStart())
async def start(m: Message, command: CommandObject, state: FSMContext, bot: Bot):
    await state.clear()
    arg = command.args or ""
    ref = int(arg) if arg.isdigit() else None
    u, new = await ensure_user(m.from_user, ref)
    if new and u["ref1"]:
        await reward_refs(bot, m.from_user.id)
    await m.answer(texts.WELCOME.format(name=m.from_user.full_name), reply_markup=kb.MAIN, parse_mode="HTML")
    if arg.startswith("chk_"):
        await redeem_cheque(m, arg[4:])
    elif arg.startswith("clan_") and arg[5:].isdigit():
        from .h_clan import join_clan
        await join_clan(m, int(arg[5:]))


async def redeem_cheque(m: Message, code):
    c = await db.one("SELECT * FROM cheques WHERE code=?", code)
    if not c or c["used_by"]:
        return await m.answer("❌ Chek topilmadi yoki allaqachon ishlatilgan.")
    if c["creator"] == m.from_user.id:
        return await m.answer("❌ O'zingiz yaratgan chekni ishlata olmaysiz.")
    await db.execute("UPDATE cheques SET used_by=? WHERE code=?", m.from_user.id, code)
    await db.add(m.from_user.id, "game_bal", c["amount"])
    await m.answer(f"✅ Chek aktivlashtirildi! +{fmt(c['amount'])}⭐ o'yin balansingizga qo'shildi.")


@r.message(F.text == "🏠 Asosiy menyu")
async def home(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🏠 Asosiy menyuga qaytdingiz.", reply_markup=kb.MAIN)


@r.callback_query(F.data == "cancel")
async def cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text("❌ Amal bekor qilindi.")


# ---------------- KABINET ----------------
async def kabinet_text(uid):
    await db.collect_ms(uid)
    u = await db.get_user(uid)
    clan = await db.one("SELECT name FROM clans WHERE id=?", u["clan_id"]) if u["clan_id"] else None
    ref = "Mavjud emas"
    if u["ref1"]:
        ru = await db.get_user(u["ref1"])
        ref = ru["name"] if ru else str(u["ref1"])
    from datetime import datetime
    reg = datetime.fromtimestamp(u["created_at"]).strftime("%d/%m/%Y")
    return (f"👤 <b>KABINET</b>\n\n📝 Ism: {u['name']}\n🆔 ID: <code>{uid}</code>\n🤝 Sizni taklif qilgan: {ref}\n\n"
            f"💰 <b>Balanslar</b>\n⭐ O'yin Starslari: {fmt(u['game_bal'])}\n⭐ Yechish: {fmt(u['withdraw_bal'])}\n"
            f"⭐ Sarmoya: {fmt(u['invest'])}\n⭐ Daromad: {fmt(u['profit'])}\n💎 MultiStars: {fmt(u['multistars'])}\n\n"
            f"📊 <b>Faoliyat</b>\n⚔️ Klan: {clan['name'] if clan else 'Mavjud emas'}\n📅 Ro'yxatdan o'tgan: {reg}")


@r.message(F.text == "👤 Kabinet")
async def kabinet(m: Message, state: FSMContext):
    await state.clear()
    await ensure_user(m.from_user)
    await m.answer(await kabinet_text(m.from_user.id), reply_markup=kb.KABINET, parse_mode="HTML")


@r.callback_query(F.data == "kab")
async def kab_cb(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text(await kabinet_text(c.from_user.id), reply_markup=kb.KABINET, parse_mode="HTML")


@r.callback_query(F.data == "dep")
async def dep(c: CallbackQuery):
    await c.message.edit_text("⭐ <b>Telegram Stars orqali avtomatik hisob to'ldirish</b>\n\n<i>Qancha Stars depozit qilmoqchisiz?</i>",
                              reply_markup=kb.DEPOSIT, parse_mode="HTML")


async def send_invoice(bot: Bot, chat_id, amount: int):
    await bot.send_invoice(chat_id, title=f"{amount} ⭐ Stars", description=f"Balansingizga {amount}⭐ qo'shiladi",
                           payload=f"dep:{amount}", currency="XTR", prices=[LabeledPrice(label=f"{amount} Stars", amount=amount)],
                           provider_token="")


@r.callback_query(F.data.startswith("pay:"))
async def pay(c: CallbackQuery, state: FSMContext, bot: Bot):
    v = c.data[4:]
    if v == "other":
        await state.set_state(S.dep_amount)
        return await c.message.answer("✏️ Qancha Stars kiritmoqchisiz? Raqam yozing (masalan: 75)", reply_markup=kb.CANCEL)
    await c.answer()
    await send_invoice(bot, c.from_user.id, int(v))


@r.message(S.dep_amount)
async def dep_amount(m: Message, state: FSMContext, bot: Bot):
    if not (m.text or "").isdigit() or not (1 <= int(m.text) <= 100000):
        return await m.answer("❗ Iltimos 1 dan katta son kiriting!")
    await state.clear()
    await send_invoice(bot, m.chat.id, int(m.text))


@r.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)


@r.message(F.successful_payment)
async def paid(m: Message, bot: Bot):
    amount = m.successful_payment.total_amount
    uid = m.from_user.id
    await ensure_user(m.from_user)
    await db.add(uid, "game_bal", amount)
    await db.add(uid, "invest", amount)
    await m.answer(f"✅ {amount} ⭐ Stars\nBalansingizga {amount}.00⭐ qo'shildi")
    u = await db.get_user(uid)
    if u["ref1"]:
        bonus = round(amount * config.REF_DEPOSIT_PERCENT, 2)
        await db.add(u["ref1"], "game_bal", bonus)
        try:
            await bot.send_message(u["ref1"], f"🎉 Referalingiz hisobini to'ldirdi! Sizga +{fmt(bonus)}⭐ bonus.")
        except Exception:
            pass
    for a in config.ADMIN_IDS:
        try:
            await bot.send_message(a, f"💳 Yangi depozit: {m.from_user.full_name} (<code>{uid}</code>) — {amount}⭐", parse_mode="HTML")
        except Exception:
            pass


@r.callback_query(F.data == "nft")
async def nft(c: CallbackQuery):
    me = await c.bot.get_me()
    admin = next(iter(config.ADMIN_IDS), None)
    rows = []
    if admin:
        rows.append([("🎁 Gift yuborish — Profilni ochish", f"url:tg://user?id={admin}")])
    rows += [[("✅ Gift yubordim", "nftdone")], [("↩️ Orqaga", "dep")]]
    await c.message.edit_text(
        "🎁 <b>NFT Gift orqali hisob to'ldirish</b>\n\nQanday ishlaydi?\n1️⃣ Quyidagi tugma orqali profilni oching\n"
        "2️⃣ Profilda ⋯ → 🎁 Gift yuborish ni bosing\n3️⃣ Istalgan NFT Giftni o'tkazing\n"
        "4️⃣ Admin giftni tekshirib, bozor narxidan 20% qimmatroq hisoblab balansingizga qo'shadi\n\n"
        "⚠️ <b>Muhim:</b>\n• Gift anonim bo'lmasin\n• Oddiy (NFT bo'lmagan) giftlar hisoblanmaydi\n\n"
        "📩 Giftni yuborgach «✅ Gift yubordim» ni bosing.", reply_markup=kb.inline(rows), parse_mode="HTML")


@r.callback_query(F.data == "nftdone")
async def nftdone(c: CallbackQuery, bot: Bot):
    for a in config.ADMIN_IDS:
        try:
            await bot.send_message(a, f"🎁 {c.from_user.full_name} (<code>{c.from_user.id}</code>) NFT gift yubordim dedi. Tekshiring va /addbal bilan qo'shing.", parse_mode="HTML")
        except Exception:
            pass
    await c.message.edit_text("✅ Xabaringiz adminga yetkazildi. Tekshiruvdan so'ng balansingizga qo'shiladi.")


@r.callback_query(F.data == "wd")
async def wd(c: CallbackQuery, state: FSMContext):
    u = await db.get_user(c.from_user.id)
    if u["withdraw_bal"] < config.MIN_WITHDRAW:
        return await c.answer(f"❌ Minimal Stars yechish: {config.MIN_WITHDRAW}⭐\nYechish balansingiz: {fmt(u['withdraw_bal'])}", show_alert=True)
    await state.set_state(S.wd_amount)
    await c.message.answer(f"📤 Yechish balansingiz: {fmt(u['withdraw_bal'])}⭐\nQancha yechmoqchisiz? (kamida {config.MIN_WITHDRAW})", reply_markup=kb.CANCEL)


@r.message(S.wd_amount)
async def wd_amount(m: Message, state: FSMContext, bot: Bot):
    if not (m.text or "").isdigit() or int(m.text) < config.MIN_WITHDRAW:
        return await m.answer(f"❗ Kamida {config.MIN_WITHDRAW} kiriting.")
    amount = int(m.text)
    if not await db.take(m.from_user.id, "withdraw_bal", amount):
        return await m.answer("❌ Yechish balansingizda yetarli mablag' yo'q.")
    await state.clear()
    wid = await db.val("INSERT INTO withdrawals (user_id, amount, status, created_at) VALUES (?,?,?,?) RETURNING id",
                       m.from_user.id, amount, "pending", db.now())
    await m.answer("✅ So'rovingiz adminga yuborildi. Tez orada ko'rib chiqiladi.")
    for a in config.ADMIN_IDS:
        try:
            await bot.send_message(a, f"📤 Yechish so'rovi #{wid}\n👤 {m.from_user.full_name} (<code>{m.from_user.id}</code>)\n⭐ {amount}",
                                   reply_markup=kb.inline([[("✅ To'landi", f"wdok:{wid}"), ("❌ Rad etish", f"wdno:{wid}")]]), parse_mode="HTML")
        except Exception:
            pass


@r.callback_query(F.data.startswith("wdok:") | F.data.startswith("wdno:"))
async def wd_decide(c: CallbackQuery, bot: Bot):
    if c.from_user.id not in config.ADMIN_IDS:
        return await c.answer("Ruxsat yo'q", show_alert=True)
    ok = c.data.startswith("wdok:")
    wid = int(c.data[5:])
    w = await db.one("SELECT * FROM withdrawals WHERE id=?", wid)
    if not w or w["status"] != "pending":
        return await c.answer("Allaqachon ko'rib chiqilgan")
    await db.execute("UPDATE withdrawals SET status=? WHERE id=?", "paid" if ok else "rejected", wid)
    if ok:
        await db.add(w["user_id"], "withdrawn", w["amount"])
        msg = f"✅ {fmt(w['amount'])}⭐ yechish so'rovingiz to'landi!"
    else:
        await db.add(w["user_id"], "withdraw_bal", w["amount"])
        msg = f"❌ {fmt(w['amount'])}⭐ yechish so'rovingiz rad etildi, mablag' qaytarildi."
    try:
        await bot.send_message(w["user_id"], msg)
    except Exception:
        pass
    await c.message.edit_text(c.message.text + ("\n\n✅ To'landi" if ok else "\n\n❌ Rad etildi"))


@r.callback_query(F.data == "tr")
async def tr(c: CallbackQuery, state: FSMContext):
    u = await db.get_user(c.from_user.id)
    await state.set_state(S.tr_id)
    await c.message.answer(f"💸 <b>PUL O'TKAZISH</b>\n\n👤 Pul yubormoqchi bo'lgan do'stingizning ID raqamini kiriting:\n\n"
                           f"💳 O'yin balansingiz: {fmt(u['game_bal'])}⭐\n💰 Komissiya: 5%", reply_markup=kb.CANCEL, parse_mode="HTML")


@r.message(S.tr_id)
async def tr_id(m: Message, state: FSMContext):
    if not (m.text or "").isdigit() or not await db.get_user(int(m.text)) or int(m.text) == m.from_user.id:
        return await m.answer("❌ Bunday foydalanuvchi topilmadi. Qayta kiriting.", reply_markup=kb.CANCEL)
    await state.update_data(to=int(m.text))
    await state.set_state(S.tr_amount)
    await m.answer("💰 Qancha o'tkazmoqchisiz?", reply_markup=kb.CANCEL)


@r.message(S.tr_amount)
async def tr_amount(m: Message, state: FSMContext, bot: Bot):
    if not (m.text or "").isdigit() or int(m.text) < 1:
        return await m.answer("❗ Iltimos 1 dan katta son kiriting!")
    amount = int(m.text)
    total = amount * (1 + config.TRANSFER_FEE)
    if not await db.take(m.from_user.id, "game_bal", total):
        return await m.answer(f"❌ Yetarli mablag' yo'q. Komissiya bilan kerak: {fmt(total)}⭐")
    to = (await state.get_data())["to"]
    await state.clear()
    await db.add(to, "game_bal", amount)
    await m.answer(f"✅ {amount}⭐ muvaffaqiyatli o'tkazildi (komissiya {fmt(total - amount)}⭐).")
    try:
        await bot.send_message(to, f"💸 {m.from_user.full_name} sizga {amount}⭐ o'tkazdi!")
    except Exception:
        pass


@r.callback_query(F.data == "reinv")
async def reinv(c: CallbackQuery):
    u = await db.get_user(c.from_user.id)
    amt = u["withdraw_bal"]
    if amt <= 0:
        return await c.answer("❌ Yechish balansingiz 0 — qayta sarmoya qilish uchun mablag' yo'q!", show_alert=True)
    await db.take(c.from_user.id, "withdraw_bal", amt)
    await db.add(c.from_user.id, "game_bal", amt * (1 + config.REINVEST_BONUS))
    await c.message.answer(f"🎁 {fmt(amt)}⭐ qayta sarmoya qilindi va +10% bonus bilan o'yin balansiga {fmt(amt * 1.1)}⭐ tushdi!")


@r.callback_query(F.data == "chk")
async def chk(c: CallbackQuery, state: FSMContext):
    u = await db.get_user(c.from_user.id)
    await state.set_state(S.chk_amount)
    await c.message.answer(f"🎁 <b>Chek yaratish</b>\n\n💰 O'yin balansingiz: {fmt(u['game_bal'])}⭐\n\nQancha miqdorda chek yaratmoqchisiz? Summani yozing (masalan: 50).",
                           reply_markup=kb.CANCEL, parse_mode="HTML")


@r.message(S.chk_amount)
async def chk_amount(m: Message, state: FSMContext, bot: Bot):
    if not (m.text or "").isdigit() or int(m.text) < 1:
        return await m.answer("❗ Iltimos 1 dan katta son kiriting!")
    amount = int(m.text)
    if not await db.take(m.from_user.id, "game_bal", amount):
        return await m.answer("❌ O'yin balansingizda yetarli mablag' yo'q.")
    await state.clear()
    code = secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")
    await db.execute("INSERT INTO cheques (code, creator, amount) VALUES (?,?,?)", code, m.from_user.id, amount)
    me = await bot.get_me()
    await m.answer(f"✅ Chek yaratildi: {amount}⭐\n\n🔗 https://t.me/{me.username}?start=chk_{code}\n\nBu havolani do'stingizga yuboring.")


@r.callback_query(F.data == "promo")
async def promo(c: CallbackQuery, state: FSMContext):
    await state.set_state(S.promo)
    await c.message.answer("🎟 Promokodni kiriting:", reply_markup=kb.CANCEL)


@r.message(S.promo)
async def promo_enter(m: Message, state: FSMContext):
    await state.clear()
    code = (m.text or "").strip()
    p = await db.one("SELECT * FROM promos WHERE code=?", code)
    if not p or p["uses_left"] <= 0:
        return await m.answer("😞 Afsus, promokod topilmadi")
    if await db.one("SELECT 1 AS x FROM promo_uses WHERE code=? AND user_id=?", code, m.from_user.id):
        return await m.answer("❌ Bu promokodni allaqachon ishlatgansiz.")
    await db.execute("INSERT INTO promo_uses (code, user_id) VALUES (?,?)", code, m.from_user.id)
    await db.execute("UPDATE promos SET uses_left=uses_left-1 WHERE code=?", code)
    await db.add(m.from_user.id, "game_bal", p["amount"])
    await m.answer(f"✅ Promokod aktivlashtirildi! +{fmt(p['amount'])}⭐")


@r.callback_query(F.data == "msgadm")
async def msgadm(c: CallbackQuery, state: FSMContext):
    await state.set_state(S.msgadm)
    await c.message.answer("📊 To'lovni isbotlovchi chek, biror xujjat, screenshot yoki video xabar bo'lsa yuboring.\n\n"
                           "⚠️ Diqqat: barcha turdagi materiallar qabul qilinadi (Pdf, Screenshot, Video, Photo, ovozli xabar va h-kz)", reply_markup=kb.CANCEL)


@r.message(S.msgadm)
async def msgadm_send(m: Message, state: FSMContext, bot: Bot):
    await state.clear()
    for a in config.ADMIN_IDS:
        try:
            await bot.send_message(a, f"💬 Xabar: {m.from_user.full_name} (<code>{m.from_user.id}</code>)\nJavob berish: /reply {m.from_user.id} matn", parse_mode="HTML")
            await m.copy_to(a)
        except Exception:
            pass
    await m.answer("✅ Xabaringiz adminga yetkazildi!")


# ---------------- REFERAL ----------------
@r.message(F.text == "🔗 Referal")
async def referal(m: Message, bot: Bot):
    await ensure_user(m.from_user)
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start={m.from_user.id}"
    cnt = await db.val("SELECT COUNT(*) AS c FROM users WHERE ref1=?", m.from_user.id)
    a, b, c = config.REF_REWARDS
    await m.answer(f"💰 <b>Referal orqali pul ishlash tizimi:</b>\n\n1️⃣ 1-bosqich: {a}⭐ — to'g'ridan-to'g'ri taklif qilgan referalingiz uchun!\n"
                   f"2️⃣ 2-bosqich: {b}⭐ — referalingiz taklif qilgan referal uchun!\n3️⃣ 3-bosqich: {c}⭐ — 3-bosqichdagi referal uchun!\n"
                   f"➕ Referalingiz hisobini to'ldirsa — 10% bonus!\n\n🔗 Sizning referal havolangiz:\n{link}\n\n👥 Sizning referallaringiz soni: {cnt}",
                   reply_markup=kb.inline([[("📤 Do'stlarga ulashish", f"url:https://t.me/share/url?url={link}")]]), parse_mode="HTML")


# ---------------- STATISTIKA ----------------
@r.message(F.text == "📊 Statistika")
async def stats(m: Message):
    t0 = db.now() - 86400
    total = await db.val("SELECT COUNT(*) AS c FROM users")
    today = await db.val("SELECT COUNT(*) AS c FROM users WHERE created_at>?", t0)
    inv = await db.val("SELECT COALESCE(SUM(invest),0) AS s FROM users")
    wd = await db.val("SELECT COALESCE(SUM(withdrawn),0) AS s FROM users")
    gb = await db.val("SELECT COALESCE(SUM(game_bal),0) AS s FROM users")
    ms = await db.val("SELECT COALESCE(SUM(multistars),0) AS s FROM users")
    miners = await db.val("SELECT COUNT(*) AS c FROM miners")
    investors = await db.val("SELECT COUNT(*) AS c FROM users WHERE invest>0")
    refs = await db.val("SELECT COUNT(*) AS c FROM users WHERE ref1 IS NOT NULL")
    clans = await db.val("SELECT COUNT(*) AS c FROM clans")
    await m.answer(f"📊 <b>LOYIHA STATISTIKASI</b>\n\n👥 <b>Obunachilar</b>\n👤 Barchasi: {total} ta\n🆕 Bugun qo'shilgan: {today} ta\n\n"
                   f"💰 <b>Moliya</b>\n💎 Jami sarmoya: {fmt(inv)}⭐\n💸 Jami yechib olingan: {fmt(wd)}⭐\n🎮 O'yin balanslaridagi jami: {fmt(gb)}⭐\n\n"
                   f"💎 <b>Faollik</b>\n💎 Jami MultiStars: {fmt(ms)}\n⛏ Jami maynerlar: {miners} ta\n💎 Sarmoya qilganlar: {investors} ta\n"
                   f"🤝 Jami referallar: {refs} ta\n⚔️ Jami klanlar: {clans} ta", reply_markup=kb.STATS, parse_mode="HTML")


@r.callback_query(F.data == "faq")
async def faq(c: CallbackQuery):
    await c.message.answer("Bu yerda tez-tez so'raladigan savollarga javoblar mavjud, sizni qiziqtirgan mavzulardan birini tanlang:", reply_markup=kb.faq_kb())


@r.callback_query(F.data.startswith("faq:"))
async def faq_item(c: CallbackQuery):
    await c.message.edit_text(texts.FAQ.get(c.data[4:], "—"), reply_markup=kb.BACK_FAQ)


TOPS = {
    "bal": ("💰 Top 20 Balanslar", "SELECT id, name, game_bal+withdraw_bal AS v FROM users ORDER BY v DESC LIMIT 20"),
    "inv": ("💳 Top depozitlar", "SELECT id, name, invest AS v FROM users ORDER BY v DESC LIMIT 20"),
    "profit": ("🏆 Top daromadlar", "SELECT id, name, profit AS v FROM users ORDER BY v DESC LIMIT 20"),
    "ref": ("👥 Top referallar", "SELECT u.id, u.name, COUNT(r.id) AS v FROM users u JOIN users r ON r.ref1=u.id GROUP BY u.id, u.name ORDER BY v DESC LIMIT 20"),
    "miner": ("⛏ Top maynerlar", "SELECT u.id, u.name, SUM(m.level*10) AS v FROM users u JOIN miners m ON m.user_id=u.id GROUP BY u.id, u.name ORDER BY v DESC LIMIT 20"),
    "ms": ("💎 Top multistarslar", "SELECT id, name, multistars AS v FROM users ORDER BY v DESC LIMIT 20"),
}


@r.callback_query(F.data.startswith("top:"))
async def top(c: CallbackQuery):
    title, q = TOPS[c.data[4:]]
    rows = await db.fetch(q)
    lines = [f"{i}. {r['name']} — {fmt(float(r['v']))}" for i, r in enumerate(rows, 1)] or ["Hozircha bo'sh"]
    await c.message.answer(f"<b>{title}</b>\n\n" + "\n".join(lines), parse_mode="HTML")


# ---------------- 2-QISM ----------------
@r.message(F.text == "✨ 2-Qism")
async def part2(m: Message):
    await m.answer("✨ <b>2-QISM — QO'SHIMCHA BO'LIM</b>\n\n🎁 Bonus — kunlik sovg'alar\n💱 Birja — MultiStars savdosi\n🏆 Konkurs — guruh konkurslari\n"
                   "📢 Reklama — reklama xizmatlari\n\n↩️ Orqaga qaytish uchun «Asosiy menyu» ni bosing", reply_markup=kb.PART2, parse_mode="HTML")


@r.message(F.text == "🎁 Bonus")
async def bonus(m: Message):
    await m.answer(f"🎁 Kunlik bonus mavjud\n🎁 Bonus miqdori: {config.DAILY_BONUS}⭐",
                   reply_markup=kb.inline([[(f"🎁 Kunlik bonus +{config.DAILY_BONUS}⭐", "daily")],
                                           [("👥 Guruhga o'tish", f"url:{config.GROUP_URL}")]]))


@r.callback_query(F.data == "daily")
async def daily(c: CallbackQuery):
    u = await db.get_user(c.from_user.id)
    t = db.now()
    if t - (u["last_daily"] or 0) < 86400:
        left = 86400 - (t - u["last_daily"])
        return await c.answer(f"⏳ Keyingi bonusgacha {left // 3600} soat {left % 3600 // 60} daqiqa", show_alert=True)
    n = await db.val("SELECT COUNT(*) AS c FROM users WHERE ref1=? AND created_at>?", c.from_user.id, t - 86400)
    if n < config.DAILY_REF_REQ:
        return await c.message.answer(f"❗ Kunlik bonus olish uchun siz oxirgi 24 soat ichida kamida {config.DAILY_REF_REQ} ta foydalanuvchini taklif qilgan bo'lishingiz kerak.\n\n"
                                      f"📌 Siz hozircha {n} ta foydalanuvchini taklif qilgansiz.\n👤 Yana {config.DAILY_REF_REQ - n} ta referal kerak.")
    await db.execute("UPDATE users SET last_daily=? WHERE id=?", t, c.from_user.id)
    await db.add(c.from_user.id, "withdraw_bal", config.DAILY_BONUS)
    await c.message.answer(f"✅ +{config.DAILY_BONUS}⭐ kunlik bonus yechish balansingizga tushdi!")


@r.message(F.text == "💱 Birja")
async def birja(m: Message, state: FSMContext):
    await ensure_user(m.from_user)
    await db.collect_ms(m.from_user.id)
    u = await db.get_user(m.from_user.id)
    await state.set_state(S.birja)
    await m.answer(f"💱 <b>Birja — MultiStarsni Starsga almashtirish</b>\n\nKurs: 100💎 = 1⭐\n💎 Balansingiz: {fmt(u['multistars'])}\n\n"
                   "Qancha MultiStars almashtirmoqchisiz? (kamida 100)", reply_markup=kb.CANCEL, parse_mode="HTML")


@r.message(S.birja)
async def birja_do(m: Message, state: FSMContext):
    if not (m.text or "").isdigit() or int(m.text) < config.MS_RATE:
        return await m.answer("❗ Kamida 100 kiriting.", reply_markup=kb.CANCEL)
    stars = int(m.text) // config.MS_RATE
    cost = stars * config.MS_RATE
    if not await db.take(m.from_user.id, "multistars", cost):
        return await m.answer("❌ MultiStars yetarli emas.")
    await state.clear()
    await db.add(m.from_user.id, "game_bal", stars)
    await m.answer(f"✅ {cost}💎 → {stars}⭐ o'yin balansingizga tushdi!")


@r.message(F.text == "🏆 Konkurs")
async def konkurs(m: Message):
    await m.answer("🏆 Konkurslar rasmiy guruhimizda e'lon qilinadi. Kuzatib boring!",
                   reply_markup=kb.inline([[("👥 Guruhga o'tish", f"url:{config.GROUP_URL}")]]))


@r.message(F.text == "📢 Reklama")
async def reklama(m: Message):
    await ensure_user(m.from_user)
    total = await db.val("SELECT COUNT(*) AS c FROM users")
    u = await db.get_user(m.from_user.id)
    rows = []
    for p in (25, 50, 75, 100):
        n = max(1, total * p // 100)
        rows.append([(f"{p}% auditoriya - {n} foydalanuvchi - {n}⭐", f"ad:{p}")])
    await m.answer(f"📢 <b>REKLAMA</b>\n\n📌 Reklamangiz faol va jonli foydalanuvchilarga yuboriladi\n📌 To'lov o'yin balansingizdan yechiladi\n"
                   f"⭐ Sizning o'yin balansingiz: {fmt(u['game_bal'])}\n\nOpsiyani tanlang:", reply_markup=kb.inline(rows), parse_mode="HTML")


@r.callback_query(F.data.startswith("ad:"))
async def ad_pick(c: CallbackQuery, state: FSMContext):
    p = int(c.data[3:])
    total = await db.val("SELECT COUNT(*) AS c FROM users")
    n = max(1, total * p // 100)
    u = await db.get_user(c.from_user.id)
    if u["game_bal"] < n:
        return await c.answer("❌ O'yin balansingizda yetarli mablag' yo'q", show_alert=True)
    await state.set_state(S.ad_msg)
    await state.update_data(n=n)
    await c.message.answer("✉️ Reklama xabaringizni yuboring (matn, rasm yoki video):", reply_markup=kb.CANCEL)


@r.message(S.ad_msg)
async def ad_send(m: Message, state: FSMContext, bot: Bot):
    n = (await state.get_data())["n"]
    await state.clear()
    if not await db.take(m.from_user.id, "game_bal", n):
        return await m.answer("❌ Mablag' yetarli emas.")
    users = await db.fetch("SELECT id FROM users ORDER BY RANDOM() LIMIT ?", n)
    await m.answer("⏳ Yuborilmoqda...")
    ok = await broadcast(bot, m, [u["id"] for u in users])
    await m.answer(f"✅ Reklama {ok} ta foydalanuvchiga yuborildi.")


async def broadcast(bot, m: Message, ids):
    import asyncio
    ok = 0
    for i in ids:
        try:
            await m.copy_to(i)
            ok += 1
        except Exception:
            pass
        await asyncio.sleep(0.05)
    return ok


# ---------------- ADMIN ----------------
def is_admin(m):
    return m.from_user.id in config.ADMIN_IDS


@r.message(Command("admin"))
async def admin(m: Message):
    if not is_admin(m):
        return
    await m.answer("👑 <b>Admin buyruqlari</b>\n\n/addbal ID miqdor [game|withdraw|ms] — balans qo'shish (manfiy ham bo'ladi)\n"
                   "/newpromo KOD miqdor soni — promokod yaratish\n/reply ID matn — foydalanuvchiga javob\n"
                   "/send — xabarga javob (reply) qilib yozsangiz, hammaga yuboriladi\n/user ID — foydalanuvchi ma'lumoti", parse_mode="HTML")


@r.message(Command("addbal"))
async def addbal(m: Message, command: CommandObject):
    if not is_admin(m):
        return
    try:
        p = command.args.split()
        uid, amount = int(p[0]), float(p[1])
        field = {"game": "game_bal", "withdraw": "withdraw_bal", "ms": "multistars"}[p[2] if len(p) > 2 else "game"]
    except Exception:
        return await m.answer("Format: /addbal ID miqdor [game|withdraw|ms]")
    if not await db.get_user(uid):
        return await m.answer("Foydalanuvchi topilmadi")
    await db.add(uid, field, amount)
    if field == "game_bal" and amount > 0:
        await db.add(uid, "invest", amount)
    await m.answer("✅ Bajarildi")
    try:
        await m.bot.send_message(uid, f"💰 Balansingizga {amount}⭐ qo'shildi (admin).")
    except Exception:
        pass


@r.message(Command("newpromo"))
async def newpromo(m: Message, command: CommandObject):
    if not is_admin(m):
        return
    try:
        code, amount, uses = command.args.split()
        await db.execute("INSERT INTO promos (code, amount, uses_left) VALUES (?,?,?)", code, float(amount), int(uses))
    except Exception:
        return await m.answer("Format: /newpromo KOD miqdor soni")
    await m.answer(f"✅ Promokod {code} yaratildi: {amount}⭐ × {uses} marta")


@r.message(Command("reply"))
async def reply_user(m: Message, command: CommandObject):
    if not is_admin(m):
        return
    try:
        uid, text = command.args.split(maxsplit=1)
        await m.bot.send_message(int(uid), f"📩 Admin javobi:\n\n{text}")
        await m.answer("✅ Yuborildi")
    except Exception:
        await m.answer("Format: /reply ID matn")


@r.message(Command("user"))
async def user_info(m: Message, command: CommandObject):
    if not is_admin(m) or not (command.args or "").isdigit():
        return
    await m.answer(await kabinet_text(int(command.args)), parse_mode="HTML")


@r.message(Command("send"))
async def send_all(m: Message):
    if not is_admin(m) or not m.reply_to_message:
        return await m.answer("Yubormoqchi bo'lgan xabarga reply qilib /send yozing.") if is_admin(m) else None
    ids = [u["id"] for u in await db.fetch("SELECT id FROM users")]
    await m.answer(f"⏳ {len(ids)} ta foydalanuvchiga yuborilmoqda...")
    ok = await broadcast(m.bot, m.reply_to_message, ids)
    await m.answer(f"✅ {ok} ta foydalanuvchiga yuborildi.")
