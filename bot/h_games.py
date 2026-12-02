import random
import asyncio
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery

from . import db, kb

from .media import edit_menu

r = Router()
rng = random.SystemRandom()
SESS = {}  # uid -> o'yin holati (mines, blackjack)

NAMES = {"bj": "🃏 Blackjack 21", "slot": "🎰 Slot", "chest": "🔒 Sandiq", "cups": "🥤 Stakanlar", "trade": "📈 Treydirlik",
         "treasure": "💎 Xazina qidirish", "mines": "💣 Minalar maydoni", "crash": "📉 Crash"}
MINES_COUNTS = [1, 3, 5, 7, 10, 12, 15, 20, 24]


class G(StatesGroup):
    stake = State()


async def finish(uid, game, stake, win, fee=True):
    """Yutuqni yozadi va komissiyadan keyingi sof yutuqni qaytaradi."""
    if fee and win > stake:
        fee = db.fee_amount("win", win - stake)
        win = round(win - fee, 2)
        await db.log_fee(uid, "win", fee, game)
    if win > 0:
        await db.add(uid, "game_bal", win)
        if win > stake:
            await db.add(uid, "profit", win - stake)
    await db.execute("INSERT INTO game_log (user_id, game, stake, win, created_at) VALUES (?,?,?,?,?)", uid, game, stake, win, db.now())
    return win


@r.message(F.text == "🎮 O'yinlar")
async def games(m: Message, state: FSMContext):
    from .h_main import ensure_user
    await state.clear()
    u, _ = await ensure_user(m.from_user)
    from .media import menu
    await menu(m, "games", "🎮 <b>GAME ZONE — OMAD SINOV MAYDONI!</b> 🔥\n\n⚔️ PvP: Lotareya, Mafiya, Blackjack 21, Tosh–Qaychi–Qog'oz — raqibingni yeng, bankning 90% ini ol!\n🎰 Oddiy o'yinlar: Blackjack, Slot, Sandiq, Ruletka, Stakanlar, "
                   "Treydirlik, Xazina qidirish, Minalar maydoni, Crash — omadingni sina!\n\n🏆 Yutganing — darhol O'yin balansingga tushadi.\n\n"
                   f"💰 Sizning o'yin balansingiz: {u['game_bal']:.2f}⭐\n\n👇 O'yinni tanla va boshlaymiz!", reply_markup=kb.GAMES, parse_mode="HTML")



@r.callback_query(F.data.in_({"g:rl5", "g:rl50"}))
async def roulette(c: CallbackQuery):
    stake = 5 if c.data == "g:rl5" else 50
    uid = c.from_user.id
    if not await db.take(uid, "game_bal", stake):
        return await c.answer(f"❌ O'yin balansingizda {stake}⭐ yo'q", show_alert=True)
    mult = rng.choices([0, 1.5, 2, 3, 5], weights=[55, 25, 12, 6, 2])[0]
    win = stake * mult
    win = await finish(uid, "roulette", stake, win)
    await c.message.answer(f"🎡 Ruletka aylandi... <b>x{mult}</b>\n" + (f"🎉 Yutuq: {win:.2f}⭐" if win else f"😞 {stake}⭐ yutqazdingiz"),
                           reply_markup=kb.inline([[("🔄 Yana", c.data)]]), parse_mode="HTML")
    await c.answer()


def stake_kb(game):
    return kb.inline([[(f"{v}⭐", f"st:{game}:{v}") for v in (5, 10, 25)], [(f"{v}⭐", f"st:{game}:{v}") for v in (50, 100, 500)],
                      [("✏️ Boshqa miqdor", f"st:{game}:x")]])


@r.callback_query(F.data.startswith("g:"))
async def pick(c: CallbackQuery):
    g = c.data[2:]
    u = await db.get_user(c.from_user.id)
    await c.message.answer(f"{NAMES[g]}\n\n💰 O'yin balansingiz: {u['game_bal']:.2f}⭐\nStavkani tanlang:", reply_markup=stake_kb(g))
    await c.answer()


@r.callback_query(F.data.startswith("st:"))
async def stake_pick(c: CallbackQuery, state: FSMContext, bot: Bot):
    _, g, v = c.data.split(":")
    if v == "x":
        await state.set_state(G.stake)
        await state.update_data(game=g)
        return await c.message.answer("✏️ Stavka miqdorini yozing:", reply_markup=kb.CANCEL)
    await c.answer()
    await start_game(c.message, c.from_user.id, g, int(v), bot)


@r.message(G.stake)
async def stake_custom(m: Message, state: FSMContext, bot: Bot):
    if not (m.text or "").isdigit() or int(m.text) < 1:
        return await m.answer("❗ Iltimos 1 dan katta son kiriting!")
    g = (await state.get_data())["game"]
    await state.clear()
    await start_game(m, m.from_user.id, g, int(m.text), bot)


async def start_game(msg: Message, uid, g, stake, bot: Bot):
    if g == "mines" and not (10 <= stake <= 1000):
        return await msg.answer("❗ Minalar maydonida stavka 10⭐ dan 1000⭐ gacha.")
    if not await db.take(uid, "game_bal", stake):
        return await msg.answer(f"❗ {stake}⭐ tikish uchun balans yetarli emas — Kabinet orqali balansni to'ldirib, o'yinga qayting.")
    again = kb.inline([[("🔄 Yana o'ynash", f"g:{g}")]])
    if g == "slot":
        d = await bot.send_dice(msg.chat.id, emoji="🎰")
        await asyncio.sleep(2.2)
        v = d.dice.value - 1
        sym = [v & 3, (v >> 2) & 3, (v >> 4) & 3]
        if d.dice.value == 64:
            mult = 10
        elif sym[0] == sym[1] == sym[2]:
            mult = 5
        elif sym[0] == sym[1] or sym[1] == sym[2]:
            mult = 1.2
        else:
            mult = 0
        win = stake * mult
        win = await finish(uid, g, stake, win)
        return await msg.answer(f"🎉 x{mult} — yutuq {win:.2f}⭐" if win else f"😞 {stake}⭐ yutqazdingiz", reply_markup=again)
    if g == "treasure":
        d = await bot.send_dice(msg.chat.id, emoji="🎲")
        await asyncio.sleep(3)
        mult = {6: 3, 5: 2}.get(d.dice.value, 0)
        win = stake * mult
        win = await finish(uid, g, stake, win)
        return await msg.answer(f"💎 Xazina topildi! x{mult} — {win:.2f}⭐" if win else f"🕳 Xazina topilmadi. {stake}⭐ yutqazdingiz", reply_markup=again)
    if g in ("chest", "cups"):
        SESS[uid] = {"g": g, "stake": stake, "win": rng.randint(0, 2)}
        icon = "🔒" if g == "chest" else "🥤"
        return await msg.answer(f"{icon} 3 tadan bittasida yutuq bor (x2.8). Tanlang:",
                                reply_markup=kb.inline([[(f"{icon} {i + 1}", f"pk:{i}") for i in range(3)]]))
    if g == "trade":
        SESS[uid] = {"g": g, "stake": stake}
        return await msg.answer("📈 Narx qayerga ketadi? (x1.9)", reply_markup=kb.inline([[("📈 Yuqoriga", "tr:up"), ("📉 Pastga", "tr:down")]]))
    if g == "crash":
        SESS[uid] = {"g": g, "stake": stake}
        return await msg.answer("📉 Qaysi koeffitsiyentda chiqasiz? Grafik shu nuqtaga yetsa yutasiz.",
                                reply_markup=kb.inline([[(f"x{t}", f"cr:{t}") for t in (1.5, 2, 3)], [(f"x{t}", f"cr:{t}") for t in (5, 10)]]))
    if g == "mines":
        SESS[uid] = {"g": g, "stake": stake}
        rows = [[(str(n), f"mc:{n}") for n in MINES_COUNTS[:5]], [(str(n), f"mc:{n}") for n in MINES_COUNTS[5:]]]
        return await msg.answer("💣 Minalar sonini tanlang:", reply_markup=kb.inline(rows))
    if g == "bj":
        deck = [v for v in ["A", 2, 3, 4, 5, 6, 7, 8, 9, 10, "J", "Q", "K"] for _ in range(4)]
        rng.shuffle(deck)
        s = {"g": g, "stake": stake, "deck": deck, "p": [deck.pop(), deck.pop()], "d": [deck.pop(), deck.pop()]}
        SESS[uid] = s
        if score(s["p"]) == 21:
            return await bj_end(msg, uid, blackjack=True)
        return await msg.answer(bj_text(s), reply_markup=BJ_KB, parse_mode="HTML")


@r.callback_query(F.data.startswith("pk:"))
async def pick_box(c: CallbackQuery):
    s = SESS.pop(c.from_user.id, None)
    if not s:
        return await c.answer("O'yin topilmadi")
    i = int(c.data[3:])
    win = s["stake"] * 2.8 if i == s["win"] else 0
    win = await finish(c.from_user.id, s["g"], s["stake"], win)
    icon = "🔒" if s["g"] == "chest" else "🥤"
    res = " ".join("💰" if k == s["win"] else icon for k in range(3))
    await edit_menu(c.message, f"{res}\n\n" + (f"🎉 Yutdingiz! +{win:.2f}⭐" if win else f"😞 Bo'sh chiqdi. {s['stake']}⭐ yutqazdingiz"),
                              reply_markup=kb.inline([[("🔄 Yana o'ynash", f"g:{s['g']}")]]))


@r.callback_query(F.data.startswith("tr:"))
async def trade(c: CallbackQuery):
    s = SESS.pop(c.from_user.id, None)
    if not s:
        return await c.answer("O'yin topilmadi")
    move = rng.choice(["up", "down"])
    win = s["stake"] * 1.9 if move == c.data[3:] else 0
    win = await finish(c.from_user.id, "trade", s["stake"], win)
    await edit_menu(c.message, ("📈 Narx ko'tarildi!" if move == "up" else "📉 Narx tushdi!") + "\n" +
                              (f"🎉 +{win:.2f}⭐" if win else f"😞 {s['stake']}⭐ yutqazdingiz"),
                              reply_markup=kb.inline([[("🔄 Yana o'ynash", "g:trade")]]))


@r.callback_query(F.data.startswith("cr:"))
async def crash(c: CallbackQuery):
    s = SESS.pop(c.from_user.id, None)
    if not s:
        return await c.answer("O'yin topilmadi")
    target = float(c.data[3:])
    point = max(1.0, round(0.97 / (1 - rng.random()), 2))
    win = s["stake"] * target if point >= target else 0
    win = await finish(c.from_user.id, "crash", s["stake"], win)
    await edit_menu(c.message, f"📉 Grafik x{point} da qulab tushdi!\nSizning nuqtangiz: x{target}\n\n" +
                              (f"🎉 Yutuq: {win:.2f}⭐" if win else f"😞 {s['stake']}⭐ yutqazdingiz"),
                              reply_markup=kb.inline([[("🔄 Yana o'ynash", "g:crash")]]))


# ---------- MINALAR ----------
def mines_mult(m, opened):
    k = 1.0
    for i in range(opened):
        k *= (25 - i) / (25 - m - i)
    return round(k * 0.98, 2)


def mines_board(s, reveal=False):
    rows = []
    for y in range(5):
        row = []
        for x in range(5):
            i = y * 5 + x
            if i in s["open"]:
                t = "💎"
            elif reveal and i in s["bombs"]:
                t = "💣"
            else:
                t = "⬜"
            row.append((t, f"mo:{i}"))
        rows.append(row)
    if not reveal and s["open"]:
        rows.append([(f"💰 YUTUQNI OLISH ({s['stake'] * mines_mult(s['m'], len(s['open'])):.2f}⭐)", "mcash")])
    return kb.inline(rows)


@r.callback_query(F.data.startswith("mc:"))
async def mines_count(c: CallbackQuery):
    s = SESS.get(c.from_user.id)
    if not s or s["g"] != "mines":
        return await c.answer("O'yin topilmadi")
    s["m"] = int(c.data[3:])
    s["bombs"] = set(rng.sample(range(25), s["m"]))
    s["open"] = set()
    await edit_menu(c.message, f"💣 Minalar: {s['m']} | Stavka: {s['stake']}⭐\nKataklarni oching:", reply_markup=mines_board(s))


@r.callback_query(F.data.startswith("mo:"))
async def mines_open(c: CallbackQuery):
    uid = c.from_user.id
    s = SESS.get(uid)
    if not s or "bombs" not in s:
        return await c.answer("O'yin tugagan")
    i = int(c.data[3:])
    if i in s["open"]:
        return await c.answer()
    if i in s["bombs"]:
        SESS.pop(uid, None)
        win = await finish(uid, "mines", s["stake"], 0)
        return await edit_menu(c.message, f"💥 Minaga tushdingiz! {s['stake']}⭐ yondi.", reply_markup=mines_board(s, reveal=True))
    s["open"].add(i)
    if len(s["open"]) == 25 - s["m"]:
        return await mines_cash(c)
    k = mines_mult(s["m"], len(s["open"]))
    await edit_menu(c.message, f"💣 Minalar: {s['m']} | Stavka: {s['stake']}⭐\n💎 Topildi: {len(s['open'])} | Koeffitsiyent: x{k}",
                              reply_markup=mines_board(s))


@r.callback_query(F.data == "mcash")
async def mines_cash(c: CallbackQuery):
    uid = c.from_user.id
    s = SESS.pop(uid, None)
    if not s or not s.get("open"):
        return await c.answer("O'yin topilmadi")
    k = mines_mult(s["m"], len(s["open"]))
    win = round(s["stake"] * k, 2)
    win = await finish(uid, "mines", s["stake"], win)
    await edit_menu(c.message, f"🏆 Maydondan chiqdingiz!\n💎 Topilgan: {len(s['open'])}\nStavka: {s['stake']}⭐ → Yutuq: {win}⭐ (x{k})",
                              reply_markup=mines_board(s, reveal=True))


# ---------- BLACKJACK ----------
BJ_KB = kb.inline([[("🃏 Karta olish", "bjh"), ("✋ To'xtash", "bjs")]])


def new_deck():
    d = [v for v in ["A", 2, 3, 4, 5, 6, 7, 8, 9, 10, "J", "Q", "K"] for _ in range(4)]
    rng.shuffle(d)
    return d


def score(cards):
    t = sum(10 if c in ("J", "Q", "K") else 11 if c == "A" else c for c in cards)
    aces = cards.count("A")
    while t > 21 and aces:
        t -= 10
        aces -= 1
    return t


def bj_text(s, show=False):
    d = " ".join(map(str, s["d"])) if show else f"{s['d'][0]} ❓"
    ds = score(s["d"]) if show else "?"
    return (f"🃏 <b>Blackjack 21</b> | Stavka: {s['stake']}⭐\n\n🤖 Diler: {d} ({ds})\n"
            f"👤 Siz: {' '.join(map(str, s['p']))} ({score(s['p'])})")


@r.callback_query(F.data == "bjh")
async def bj_hit(c: CallbackQuery):
    s = SESS.get(c.from_user.id)
    if not s or s["g"] != "bj":
        return await c.answer("O'yin topilmadi")
    s["p"].append(s["deck"].pop())
    p = score(s["p"])
    if p > 21 or (len(s["p"]) >= 5 and p <= 21):
        return await bj_end(c.message, c.from_user.id, edit=True)
    await edit_menu(c.message, bj_text(s), reply_markup=BJ_KB, parse_mode="HTML")


@r.callback_query(F.data == "bjs")
async def bj_stand(c: CallbackQuery):
    if c.from_user.id not in SESS:
        return await c.answer("O'yin topilmadi")
    await bj_end(c.message, c.from_user.id, edit=True)


async def bj_end(msg: Message, uid, edit=False, blackjack=False):
    s = SESS.pop(uid)
    p = score(s["p"])
    st, k = s["stake"], 1.8   # bank = 2 x garov, g'olib 90% ini oladi
    w = bj_ = ch = False
    if blackjack:
        win, res, w, bj_ = st * k, "🔥 BLACKJACK! Darhol g'alaba!", True, True
    elif p > 21:
        win, res = 0, "💥 BUST — 21 dan oshdingiz!"
    elif len(s["p"]) >= 5:
        win, res, w, ch = st * k, "👑 5-kartalik CHARLIE — avtomatik g'alaba!", True, True
    else:
        while score(s["d"]) < 17:
            s["d"].append(s["deck"].pop())
        d = score(s["d"])
        if d > 21 or p > d:
            win, res, w = st * k, "🎉 Siz yutdingiz!", True
        elif p == d:
            win, res = st, "🤝 PUSH — garovingiz qaytarildi"
        else:
            win, res = 0, "😞 Bot yutdi"
    win = await finish(uid, "bj", st, win, fee=False)
    await db.stat(uid, "bj", w, bj_, ch)
    text = bj_text(s, show=True) + f"\n\n{res}" + (f"\n💰 +{win:.2f}⭐" if win else "")
    again = kb.inline([[("🔄 Yana o'ynash", "bj:solo")], [("↩️ Blackjackga qaytish", "bjm")]])
    if edit:
        await edit_menu(msg, text, reply_markup=again, parse_mode="HTML")
    else:
        await msg.answer(text, reply_markup=again, parse_mode="HTML")
