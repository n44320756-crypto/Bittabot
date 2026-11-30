"""PvP o'yinlar: Blackjack 21 duel, Tosh–Qaychi–Qog'oz duel, Mafiya va Lotareya bo'limlari.
Bank = 2 x garov, g'olib 90% ini oladi (10% loyiha ulushi)."""
import asyncio
import html
import random
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery

from . import db, kb, config
from .h_games import new_deck, score, SESS, BJ_KB, bj_text, bj_end

r = Router()
rng = random.SystemRandom()
SHARE = 0.9
TURN = 60          # har bir harakatga soniya
OPEN = {}          # duel_id -> {"g", "owner", "name", "stake"}
LIVE = {}          # duel_id -> holat
SEQ = [0]


class P(StatesGroup):
    stake = State()


def nm(u):
    return html.escape((u.first_name or u.username or "Foydalanuvchi")[:14])


def back(cb, t):
    return kb.inline([[(f"↩️ {t}", cb)]])


# ---------------- umumiy: statistika va top ----------------
async def my_stats(c: CallbackQuery, game, title, back_cb, back_t):
    s = await db.one("SELECT * FROM game_stats WHERE user_id=? AND game=?", c.from_user.id, game)
    if not s or not s["games"]:
        return await c.answer("Hali o'yin o'ynamagansiz!", show_alert=True)
    pct = round(100 * s["wins"] / s["games"])
    t = f"📊 <b>SIZNING {title} STATISTIKANGIZ</b>\n\n🎮 O'yinlar: {s['games']}\n🏆 G'alabalar: <b>{s['wins']}</b> ({pct}%)"
    if game.startswith("bj"):
        t += f"\n🔥 Blackjack'lar: <b>{s['bj']}</b>\n👑 Charlie'lar: <b>{s['charlie']}</b>"
    await c.message.answer(t, reply_markup=back(back_cb, back_t), parse_mode="HTML")
    await c.answer()


async def top10(c: CallbackQuery, game, title, back_cb, back_t):
    rows = await db.fetch("SELECT user_id, SUM(games) g, SUM(wins) w, SUM(bj) b FROM game_stats WHERE game LIKE ? "
                          "GROUP BY user_id ORDER BY SUM(wins) DESC, SUM(games) DESC LIMIT 10", game + "%")
    if not rows:
        return await c.answer("Hali reyting yo'q — birinchi bo'ling!", show_alert=True)
    lines = []
    for i, x in enumerate(rows, 1):
        line = f"{i}. <a href='tg://user?id={x['user_id']}'>Foydalanuvchi</a> — ID: {x['user_id']} — 🏆 {x['w']} g'olaba / 🎮 {x['g']} o'yin"
        if game.startswith("bj"):
            line += f" / 🔥 {x['b']} Blackjack" if x["b"] else ""
        else:
            line += f" ({round(100 * x['w'] / x['g']) if x['g'] else 0}%)"
        lines.append(line)
    await c.message.answer(f"🏆 <b>{title} — TOP 10 REYTING</b>\n\n" + "\n".join(lines),
                           reply_markup=back(back_cb, back_t), parse_mode="HTML")
    await c.answer()


async def ask_stake(c: CallbackQuery, state: FSMContext, g, text):
    u = await db.get_user(c.from_user.id)
    await state.set_state(P.stake)
    await state.update_data(pg=g)
    await c.message.answer(text.format(bal=f"{u['game_bal']:.0f}" if u else 0), reply_markup=kb.CANCEL, parse_mode="HTML")
    await c.answer()


# ---------------- Blackjack menyusi ----------------
BJ_INFO = (
    "🃏 <b>BLACKJACK 21 — PvP DUEL</b> 🔥\n\n<b>Qanday o'ynaladi?</b>\n"
    "1️⃣ Boshlovchi <b>boshlang'ich garovni</b> belgilaydi (masalan 10⭐) — ha, garovni boshlovchi kiritadi!\n"
    "2️⃣ Raqib ham xuddi shu summani tikib duelga qo'shiladi\n"
    "3️⃣ Har biriga 2 tadan karta beriladi, lichkada navbat bilan o'ynaysiz\n"
    "4️⃣ 🎴 <b>Karta olish</b> — 21 ga yaqinlashasan, ✋ <b>To'xtash</b> — shu ochko bilan qolasan\n\n"
    "🏆 <b>Maxsus g'alabalar:</b>\n🔥 <b>BLACKJACK</b> — 2 karta bilan 21 (masalan A + Q) = darhol g'alaba!\n"
    "👑 <b>5-kartalik CHARLIE</b> — 5 ta karta olib 21 dan oshmasang = avtomatik g'alaba!\n"
    "💥 <b>BUST</b> — 21 dan oshsang, darhol yutqazasan!\n🤝 <b>PUSH</b> — ochkolar teng bo'lsa, tikkan puling qaytariladi\n\n"
    "💰 Bank = <b>2 x garov</b>, g'olib <b>90%</b> ni oladi!\n⏰ Har bir harakatga <b>60 soniya</b> — javob bermasang avtomatik to'xtaysan.\n"
    "🤖 <b>Solo:</b> sherik kutmasdan darhol loyiha (bot) bilan o'yna!\n"
    "📋 <b>Boshlangan o'yinlar:</b> raqib topilmagan duellar saqlanib turadi — istalgan vaqtda kirib qo'shilishing mumkin!\n\n"
    "<b>Misol:</b> Garov 10⭐ bo'lsa, bank 20⭐, g'olib 18⭐ oladi!"
)
BJ_MENU = kb.inline([
    [("🚀 Duel boshlash", "bj:new")],
    [("🤖 Bot bilan o'ynash (Solo)", "bj:soloinfo")],
    [("📋 Boshlangan o'yinlar", "bj:open")],
    [("🏆 Top 10 reyting", "bj:top"), ("📊 Mening statistikam", "bj:me")],
    [("↩️ Orqaga", "pv:games")],
])
SOLO_INFO = (
    "🤖 <b>BLACKJACK 21 — SOLO (BOT BILAN)</b> 🔥\n\nSherik kerak emas — darhol loyiha bilan o'ynaysan!\n\n<b>Qanday o'ynaladi?</b>\n"
    "1️⃣ Garovni belgilaysan (masalan 10⭐)\n2️⃣ Senga va botga 2 tadan karta beriladi\n"
    "3️⃣ 🎴 <b>Karta olish</b> — 21 ga yaqinlashasan, ✋ <b>To'xtash</b> — shu ochko bilan qolasan\n"
    "4️⃣ Sen to'xtaganingdan keyin bot o'ynaydi: 17 gacha karta oladi\n\n"
    "🏆 <b>Maxsus qoidalar:</b>\n🔥 <b>BLACKJACK</b> — 2 karta bilan 21 = darhol g'alaba!\n"
    "👑 <b>5-kartalik CHARLIE</b> — 5 ta karta olib 21 dan oshmasang = avtomatik g'alaba!\n"
    "💥 <b>BUST</b> — 21 dan oshsang, darhol yutqazasan!\n🤝 <b>PUSH</b> — ochkolar teng bo'lsa, garoving qaytariladi\n\n"
    "💰 Yutsang garovingning <b>1.8 baravarini</b> olasan (bankning 90%)!\n⏰ Har bir harakatga <b>60 soniya</b> — javob bermasang avtomatik to'xtaysan."
)


@r.callback_query(F.data == "pv:games")
async def to_games(c: CallbackQuery):
    u = await db.get_user(c.from_user.id)
    await c.message.answer(f"🎮 <b>GAME ZONE</b>\n\n💰 Sizning o'yin balansingiz: {u['game_bal']:.2f}⭐\n\n👇 O'yinni tanla va boshlaymiz!",
                           reply_markup=kb.GAMES, parse_mode="HTML")
    await c.answer()


@r.callback_query(F.data == "bjm")
async def bj_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer(BJ_INFO, reply_markup=BJ_MENU, parse_mode="HTML")
    await c.answer()


@r.callback_query(F.data == "bj:soloinfo")
async def bj_solo_info(c: CallbackQuery):
    await c.message.answer(SOLO_INFO, parse_mode="HTML", reply_markup=kb.inline([
        [("🚀 Solo o'ynash", "bj:solo")], [("📊 Mening statistikam", "bj:me")], [("↩️ Orqaga", "bjm")]]))
    await c.answer()


@r.callback_query(F.data == "bj:solo")
async def bj_solo(c: CallbackQuery, state: FSMContext):
    await ask_stake(c, state, "bjsolo", "🤖 <b>Solo Blackjack — qancha Stars tikasiz?</b>\n\n💰 Sizning o'yin balansingiz: {bal}⭐\n\nMasalan: 10\n\n"
                    "Yutsangiz <b>garovingizning 1.8 baravarini</b> olasiz (bankning 90%). Yutqazsangiz garov botda qoladi.")


@r.callback_query(F.data == "bj:new")
async def bj_new(c: CallbackQuery, state: FSMContext):
    await ask_stake(c, state, "bj", "🃏 <b>Blackjack duelini qancha Stars bilan boshlamoqchisiz?</b>\n\n💰 Sizning o'yin balansingiz: {bal}⭐\n\n"
                    "Masalan: 10\n\n<b>Garovni siz belgilaysiz!</b> Raqib ham xuddi shu summani tikadi. Bank = 2 x garov, g'olib 90% oladi.")


@r.callback_query(F.data == "bj:me")
async def bj_me(c: CallbackQuery):
    await my_stats(c, "bj", "BLACKJACK", "bjm", "Blackjackga qaytish")


@r.callback_query(F.data == "bj:top")
async def bj_top(c: CallbackQuery):
    await top10(c, "bj", "BLACKJACK 21", "bjm", "Blackjackga qaytish")


async def open_list(c: CallbackQuery, g, title, sub, back_cb, back_t):
    items = [(i, d) for i, d in OPEN.items() if d["g"] == g]
    rows = [[(f"👤 {d['name']} — {d['stake']:g}⭐", f"join:{i}")] for i, d in items[:20]]
    rows.append([(f"↩️ {back_t}", back_cb)])
    t = f"📋 <b>{title}</b>\n\n" + (sub if items else "Hozircha ochiq duel yo'q — birinchi bo'lib sen boshlagin!")
    await c.message.answer(t, reply_markup=kb.inline(rows), parse_mode="HTML")
    await c.answer()


@r.callback_query(F.data == "bj:open")
async def bj_open(c: CallbackQuery):
    await open_list(c, "bj", "BOSHLANGAN BLACKJACK O'YINLARI", "Raqib kutyotgan duellar — birini tanlab qo'shil, o'yin darhol boshlanadi!",
                    "bjm", "Blackjackga qaytish")


# ---------------- Tosh–Qaychi–Qog'oz ----------------
RPS_INFO = (
    "✊ <b>TOSH–QAYCHI–QOG'OZ PvP</b>\n\n<b>Qanday o'ynaladi?</b>\n1️⃣ Garovni belgilaysiz (masalan 10⭐)\n"
    "2️⃣ Raqib ochiq duellardan birini tanlab qo'shiladi\n3️⃣ Ikkalovlon ✊✌️🖐 tanlaysiz — g'olib bankning <b>90%</b> ini oladi!\n\n"
    "✊ Tosh — ✌️ Qaychini yengadi\n✌️ Qaychi — 🖐 Qog'ozni yengadi\n🖐 Qog'oz — ✊ Toshni yengadi\n\nDurang bo'lsa — qayta tanlaysiz!"
)
RPS = {"r": "✊ Tosh", "s": "✌️ Qaychi", "p": "🖐 Qog'oz"}
BEATS = {"r": "s", "s": "p", "p": "r"}


@r.callback_query(F.data == "rps")
async def rps_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    items = [(i, d) for i, d in OPEN.items() if d["g"] == "rps"]
    rows = [[(f"👤 {d['name']} — {d['stake']:g}⭐", f"join:{i}")] for i, d in items[:15]]
    rows += [[("🚀 Duel boshlash", "rps:new")], [("🏆 Top 10 reyting", "rps:top"), ("📊 Mening statistikam", "rps:me")],
             [("🎮 Game menyusi", "pv:games")]]
    tail = "\n\n👇 Ochiq duellar:" if items else "\nHozircha ochiq duel yo'q — birinchi bo'lib sen boshlagin!"
    await c.message.answer(RPS_INFO + tail, reply_markup=kb.inline(rows), parse_mode="HTML")
    await c.answer()


@r.callback_query(F.data == "rps:new")
async def rps_new(c: CallbackQuery, state: FSMContext):
    await ask_stake(c, state, "rps", "✊ <b>Toshi–Qaychi–Qog'oz PvP — duel boshlash</b>\n\nQancha Stars garov tikasiz?\n\nMasalan: 10\n\n"
                    "<b>Garovni siz belgilaysiz!</b> Raqib ham xuddi shu summani tikadi.")


@r.callback_query(F.data == "rps:me")
async def rps_me(c: CallbackQuery):
    await my_stats(c, "rps", "TOSH–QAYCHI–QOG'OZ", "rps", "Orqaga")


@r.callback_query(F.data == "rps:top")
async def rps_top(c: CallbackQuery):
    await top10(c, "rps", "TOSH–QAYCHI–QOG'OZ", "rps", "Orqaga")


# ---------------- garov kiritish ----------------
@r.message(P.stake)
async def got_stake(m: Message, state: FSMContext, bot: Bot):
    t = (m.text or "").strip()
    if not t.isdigit() or int(t) < 1:
        return await m.answer("❌ Iltimos 1 dan katta son kiriting!\nMasalan: 10")
    stake = int(t)
    g = (await state.get_data())["pg"]
    await state.clear()
    uid = m.from_user.id
    if any(d["owner"] == uid for d in OPEN.values()):
        return await m.answer("❗ Sizda allaqachon ochiq duel bor. Avval uni bekor qiling.")
    if not await db.take(uid, "game_bal", stake):
        return await m.answer("💳 O'yin balansida mablag' yetarli emas!")
    if g == "bjsolo":
        d = new_deck()
        s = {"g": "bj", "stake": stake, "deck": d, "p": [d.pop(), d.pop()], "d": [d.pop(), d.pop()]}
        SESS[uid] = s
        if score(s["p"]) == 21:
            return await bj_end(m, uid, blackjack=True)
        return await m.answer(bj_text(s), reply_markup=BJ_KB, parse_mode="HTML")
    SEQ[0] += 1
    i = SEQ[0]
    OPEN[i] = {"g": g, "owner": uid, "name": nm(m.from_user), "stake": stake}
    title = "Blackjack 21" if g == "bj" else "Tosh–Qaychi–Qog'oz"
    await m.answer(f"✅ <b>{title}</b> dueli ochildi! Garov: {stake}⭐\n⏳ Raqib kutilmoqda — kimdir qo'shilishi bilan sizga xabar keladi.",
                   reply_markup=kb.inline([[("❌ Duelni bekor qilish", f"dcancel:{i}")]]), parse_mode="HTML")


@r.callback_query(F.data.startswith("dcancel:"))
async def duel_cancel(c: CallbackQuery):
    i = int(c.data.split(":")[1])
    d = OPEN.get(i)
    if not d or d["owner"] != c.from_user.id:
        return await c.answer("Duel topilmadi yoki allaqachon boshlangan", show_alert=True)
    OPEN.pop(i)
    await db.add(d["owner"], "game_bal", d["stake"])
    await c.message.edit_text("❌ Duel bekor qilindi. Garov qaytarildi.")


@r.callback_query(F.data.startswith("join:"))
async def join(c: CallbackQuery, bot: Bot):
    i = int(c.data.split(":")[1])
    d = OPEN.get(i)
    uid = c.from_user.id
    if not d:
        return await c.answer("Bu duel endi mavjud emas", show_alert=True)
    if d["owner"] == uid:
        return await c.answer("O'z duelingizga qo'shila olmaysiz", show_alert=True)
    if not await db.take(uid, "game_bal", d["stake"]):
        return await c.answer("💳 O'yin balansida mablag' yetarli emas!", show_alert=True)
    OPEN.pop(i, None)
    await c.answer()
    a, b = d["owner"], uid
    names = {a: d["name"], b: nm(c.from_user)}
    if d["g"] == "bj":
        await bj_start(bot, i, a, b, names, d["stake"])
    else:
        await rps_start(bot, i, a, b, names, d["stake"])


async def settle(bot, game, a, b, stake, winner, extra=None):
    """winner: uid yoki None (durang -> garovlar qaytadi)."""
    extra = extra or {}
    if winner is None:
        for u in (a, b):
            await db.add(u, "game_bal", stake)
            await db.stat(u, game)
        return 0
    prize = round(2 * stake * SHARE, 2)
    await db.add(winner, "game_bal", prize)
    await db.add(winner, "profit", prize - stake)
    await db.log_fee(winner, "win", round(2 * stake - prize, 2), game)
    for u in (a, b):
        await db.execute("INSERT INTO game_log (user_id, game, stake, win, created_at) VALUES (?,?,?,?,?)",
                         u, game, stake, prize if u == winner else 0, db.now())
        await db.stat(u, game, u == winner, extra.get(u, {}).get("bj", False), extra.get(u, {}).get("ch", False))
    return prize


# ---------------- Blackjack duel ----------------
def hand(cards):
    return " ".join(map(str, cards)) + f" ({score(cards)})"


async def bj_start(bot, i, a, b, names, stake):
    deck = new_deck()
    s = {"g": "bj", "a": a, "b": b, "names": names, "stake": stake, "deck": deck,
         "h": {a: [deck.pop(), deck.pop()], b: [deck.pop(), deck.pop()]}, "turn": a, "done": set(), "ver": 0}
    LIVE[i] = s
    for u in (a, b):
        o = b if u == a else a
        await bot.send_message(u, f"⚔️ <b>Blackjack dueli boshlandi!</b>\n{names[a]} 🆚 {names[b]} | Garov: {stake}⭐ | Bank: {2 * stake}⭐",
                               parse_mode="HTML")
    for u in (a, b):  # 2 karta bilan 21 — darhol
        if score(s["h"][u]) == 21:
            s["done"].add(u)
    if len(s["done"]):
        return await bj_finish(bot, i)
    await bj_prompt(bot, i)


async def bj_prompt(bot, i):
    s = LIVE.get(i)
    if not s:
        return
    u = s["turn"]
    o = s["b"] if u == s["a"] else s["a"]
    s["ver"] += 1
    v = s["ver"]
    await bot.send_message(u, f"🃏 Sizning navbatingiz! Garov: {s['stake']}⭐\n\n👤 Siz: {hand(s['h'][u])}\n"
                              f"🆚 {s['names'][o]}: {len(s['h'][o])} ta karta\n\n⏰ 60 soniya ichida tanlang:",
                           reply_markup=kb.inline([[("🎴 Karta olish", f"dh:{i}"), ("✋ To'xtash", f"ds:{i}")]]))
    await bot.send_message(o, f"⏳ {s['names'][u]} o'ynamoqda, kuting...")

    async def timeout():
        await asyncio.sleep(TURN)
        if LIVE.get(i) is s and s["ver"] == v:
            await bot.send_message(u, "⏰ Vaqt tugadi — avtomatik to'xtadingiz.")
            await bj_next(bot, i, u)
    asyncio.create_task(timeout())


async def bj_next(bot, i, u):
    s = LIVE[i]
    s["done"].add(u)
    o = s["b"] if u == s["a"] else s["a"]
    if o in s["done"] or score(s["h"][u]) > 21:
        return await bj_finish(bot, i)
    s["turn"] = o
    await bj_prompt(bot, i)


@r.callback_query(F.data.startswith("dh:") | F.data.startswith("ds:"))
async def bj_move(c: CallbackQuery, bot: Bot):
    i = int(c.data.split(":")[1])
    s = LIVE.get(i)
    u = c.from_user.id
    if not s or s.get("g") != "bj" or s["turn"] != u or u in s["done"]:
        return await c.answer("Hozir sizning navbatingiz emas")
    await c.answer()
    s["ver"] += 1
    if c.data.startswith("ds:"):
        await c.message.edit_text(f"✋ To'xtadingiz: {hand(s['h'][u])}")
        return await bj_next(bot, i, u)
    s["h"][u].append(s["deck"].pop())
    p = score(s["h"][u])
    if p > 21:
        await c.message.edit_text(f"💥 BUST: {hand(s['h'][u])}")
        return await bj_next(bot, i, u)
    if len(s["h"][u]) >= 5:
        await c.message.edit_text(f"👑 5-kartalik CHARLIE: {hand(s['h'][u])}")
        return await bj_next(bot, i, u)
    await bj_prompt(bot, i)
    await c.message.delete()


async def bj_finish(bot, i):
    s = LIVE.pop(i)
    a, b, h = s["a"], s["b"], s["h"]

    def rank(u):
        p, n = score(h[u]), len(h[u])
        if p > 21:
            return (0, 0)
        if p == 21 and n == 2:
            return (3, 21)
        if n >= 5:
            return (2, p)
        return (1, p)
    ra, rb = rank(a), rank(b)
    winner = a if ra > rb else b if rb > ra else None
    if ra == (0, 0) and rb == (0, 0):
        winner = None
    extra = {u: {"bj": rank(u)[0] == 3, "ch": rank(u)[0] == 2} for u in (a, b)}
    prize = await settle(bot, "bj", a, b, s["stake"], winner, extra)
    res = (f"🏆 G'olib: <b>{s['names'][winner]}</b> — +{prize:g}⭐" if winner else "🤝 PUSH — garovlar qaytarildi")
    text = (f"🃏 <b>Duel natijasi</b>\n\n{s['names'][a]}: {hand(h[a])}\n{s['names'][b]}: {hand(h[b])}\n\n{res}")
    for u in (a, b):
        await bot.send_message(u, text, parse_mode="HTML", reply_markup=back("bjm", "Blackjackga qaytish"))


# ---------------- Tosh–Qaychi–Qog'oz duel ----------------
def rps_kb(i):
    return kb.inline([[(v, f"rp:{i}:{k}") for k, v in RPS.items()]])


async def rps_start(bot, i, a, b, names, stake):
    LIVE[i] = {"g": "rps", "a": a, "b": b, "names": names, "stake": stake, "pick": {}}
    for u in (a, b):
        o = b if u == a else a
        await bot.send_message(u, f"✊ <b>Duel boshlandi!</b> Raqib: {names[o]} | Garov: {stake}⭐\n\nTanlang:",
                               reply_markup=rps_kb(i), parse_mode="HTML")


@r.callback_query(F.data.startswith("rp:"))
async def rps_pick(c: CallbackQuery, bot: Bot):
    _, i, k = c.data.split(":")
    i = int(i)
    s = LIVE.get(i)
    u = c.from_user.id
    if not s or u not in (s["a"], s["b"]) or u in s["pick"]:
        return await c.answer("Tanlov qabul qilinmadi")
    s["pick"][u] = k
    await c.message.edit_text(f"Siz tanladingiz: {RPS[k]}\n⏳ Raqib kutilmoqda...")
    await c.answer()
    if len(s["pick"]) < 2:
        return
    a, b = s["a"], s["b"]
    pa, pb = s["pick"][a], s["pick"][b]
    if pa == pb:
        s["pick"] = {}
        for x in (a, b):
            await bot.send_message(x, f"🤝 Durang! Ikkalangiz ham {RPS[pa]} tanladingiz — qayta tanlang:", reply_markup=rps_kb(i))
        return
    LIVE.pop(i)
    w = a if BEATS[pa] == pb else b
    prize = await settle(bot, "rps", a, b, s["stake"], w)
    text = (f"✊ <b>Natija</b>\n\n{s['names'][a]}: {RPS[pa]}\n{s['names'][b]}: {RPS[pb]}\n\n"
            f"🏆 G'olib: <b>{s['names'][w]}</b> — +{prize:g}⭐")
    for x in (a, b):
        await bot.send_message(x, text, parse_mode="HTML", reply_markup=back("rps", "Orqaga"))


# ---------------- Mafiya va Lotareya (guruhda o'ynaladi) ----------------
GROUP = config.GROUP_URL
GNAME = "@" + GROUP.rstrip("/").split("/")[-1]
INFO = {
    "maf": ("🕵️ <b>MAFIYA PvP</b>\n\n<b>Qanday o'ynaladi?</b>\n1. Guruhda o'yin boshlanadi, ishtirokchilar garov tikib qo'shiladi\n"
            "2. Har kimga yashirin rol beriladi: tinch aholi, mafiya, doktor, detektiv\n3. Rollar lichkaga yuboriladi\n"
            "4. Tunda mafiya o'ldiradi, doktor qutqaradi, detektiv tekshiradi\n5. Kunduzi hamma ovoz berib mafiyani topadi\n"
            "6. Oxirida g'olib jamoa <b>bankning 90% ini</b> bo'lib oladi!\n\n<b>Qoidalar:</b> Min 4, Max 20 odam.\n\n"
            f"O'yin bo'ladigan guruh: {GNAME}", "MAFIYA", "Mafiya o'yinini boshlash"),
    "lot": ("🎫 <b>LOTAREYA PvP</b>\n\n<b>Qanday o'ynaladi?</b>\n1. Guruhda lotareya ochiladi, har kim chipta sotib oladi\n"
            "2. Belgilangan vaqtda tasodifiy g'olib aniqlanadi\n3. G'olib <b>bankning 90% ini</b> oladi!\n\n"
            f"O'yin bo'ladigan guruh: {GNAME}", "LOTAREYA", "Lotareyani boshlash"),
}


@r.callback_query(F.data.in_({"pv:maf", "pv:lot"}))
async def group_game(c: CallbackQuery):
    k = c.data[3:]
    text, _, start = INFO[k]
    await c.message.answer(text, parse_mode="HTML", disable_web_page_preview=True, reply_markup=kb.inline([
        [(f"👥 {GNAME[1:]} guruhi", f"url:{GROUP}")],
        [(f"🚀 {start}", f"url:{GROUP}")],
        [("🏆 Top 10 reyting", f"pv:top:{k}"), ("📊 Mening statistikam", f"pv:me:{k}")],
        [("↩️ Orqaga", "pv:games")]]))
    await c.answer()


@r.callback_query(F.data.startswith("pv:top:") | F.data.startswith("pv:me:"))
async def group_stats(c: CallbackQuery):
    _, kind, k = c.data.split(":")
    title = INFO[k][1]
    back_t = "Mafiyaga qaytish" if k == "maf" else "Lotareyaga qaytish"
    if kind == "top":
        await top10(c, k, title, f"pv:{k}", back_t)
    else:
        await my_stats(c, k, title, f"pv:{k}", back_t)
