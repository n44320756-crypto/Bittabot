import asyncio
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from . import db, kb, config

r = Router()
lock = asyncio.Lock()


class A(StatesGroup):
    bid = State()


def win_share():
    """G'olib ulushi: komissiya yoqilgan bo'lsa bankdan fee_rate ushlanadi."""
    return 1 - db.num("fee_rate") if db.flag("fee_win") else config.AUCTION_WIN_SHARE


async def current():
    return await db.one("SELECT * FROM auctions WHERE active=1 ORDER BY id DESC LIMIT 1")


async def auction_text():
    a = await current()
    if not a or not a["last_bidder"]:
        return ("⭐ <b>AUKSION</b>\n\nHozir faol auksion yo'q.\n\n🎯 Boshlang'ich garovni qo'ying — auksionni siz boshlaysiz!\n"
                f"🏆 G'olib bankning {int(win_share() * 100)}% ini oladi\n🔄 Auksion tugagach, keyingisi avtomatik boshlanadi\n\n"
                "👇 Boshlash uchun tugmani bosing:")
    u = await db.get_user(a["last_bidder"])
    left = max(0, a["ends_at"] - db.now())
    return (f"⭐ <b>AUKSION #{a['id']}</b>\n\n🏦 Bank: {a['bank']:.2f}⭐\n👤 Oxirgi garov: {u['name'] if u else a['last_bidder']} — {a['last_bid']:.0f}⭐\n"
            f"📈 Keyingi garov: {a['last_bid'] + 1:.0f}⭐ dan {a['last_bid'] + config.AUCTION_MAX_STEP:.0f}⭐ gacha\n"
            f"⏳ Tugashiga: {left // 60} daq {left % 60} soniya\n\n🏆 G'olib bankning {int(win_share() * 100)}% ini oladi")


def auction_kb():
    return kb.inline([[("⭐ Auksionga pul tikish", "bid")], [("📣 Auksion kanalimiz", f"url:{config.CHANNEL_URL}")]])


@r.message(F.text == "⭐ Auksion")
async def auction(m: Message, state: FSMContext):
    from .h_main import ensure_user
    await state.clear()
    await ensure_user(m.from_user)
    from .media import banner
    await banner(m, "auction")
    await m.answer(await auction_text(), reply_markup=auction_kb(), parse_mode="HTML")


@r.callback_query(F.data == "bid")
async def bid(c, state: FSMContext):
    a = await current()
    if a and a["last_bidder"] == c.from_user.id:
        return await c.answer("❌ Ketma-ket 2 marta garov tika olmaysiz!", show_alert=True)
    u = await db.get_user(c.from_user.id)
    await state.set_state(A.bid)
    if a and a["last_bidder"]:
        rng = f"{a['last_bid'] + 1:.0f} dan {a['last_bid'] + config.AUCTION_MAX_STEP:.0f} gacha"
    else:
        rng = "kamida 1"
    await c.message.answer(f"💰 O'yin balansingiz: {u['game_bal']:.2f}⭐\n\nGarov miqdorini yozing ({rng}):", reply_markup=kb.CANCEL)


@r.message(A.bid)
async def bid_amount(m: Message, state: FSMContext, bot: Bot):
    if not (m.text or "").isdigit():
        return await m.answer("❗ Iltimos son kiriting.", reply_markup=kb.CANCEL)
    amount = int(m.text)
    uid = m.from_user.id
    async with lock:
        a = await current()
        if a and a["last_bidder"] == uid:
            await state.clear()
            return await m.answer("❌ Ketma-ket 2 marta garov tika olmaysiz!")
        if a and a["last_bidder"]:
            if not (a["last_bid"] < amount <= a["last_bid"] + config.AUCTION_MAX_STEP):
                return await m.answer(f"❗ Garov {a['last_bid'] + 1:.0f} dan {a['last_bid'] + config.AUCTION_MAX_STEP:.0f} gacha bo'lishi kerak.", reply_markup=kb.CANCEL)
        elif amount < 1:
            return await m.answer("❗ Iltimos 1 dan katta son kiriting!")
        if not await db.take(uid, "game_bal", amount):
            await state.clear()
            return await m.answer(f"❗ {amount}⭐ tikish uchun {amount}⭐ depozit qilishingiz kerak — Kabinet orqali balansni to'ldirib, qayting.")
        ends = db.now() + config.AUCTION_MINUTES * 60
        if a:
            prev = a["last_bidder"]
            await db.execute("UPDATE auctions SET bank=bank+?, last_bidder=?, last_bid=?, ends_at=? WHERE id=?", amount, uid, amount, ends, a["id"])
        else:
            prev = None
            await db.execute("INSERT INTO auctions (bank, last_bidder, last_bid, ends_at, active) VALUES (?,?,?,?,1)", amount, uid, amount, ends)
    await state.clear()
    await m.answer("✅ Garovingiz qabul qilindi!\n\n" + await auction_text(), reply_markup=auction_kb(), parse_mode="HTML")
    if prev and prev != uid:
        try:
            await bot.send_message(prev, f"⚠️ Sizning garovingiz oshirildi! Yangi garov: {amount}⭐. Auksionga qayting!")
        except Exception:
            pass
    if config.AUCTION_CHANNEL_ID:
        try:
            await bot.send_message(config.AUCTION_CHANNEL_ID, f"⭐ {m.from_user.full_name} garovni {amount}⭐ ga oshirdi!")
        except Exception:
            pass


async def watcher(bot: Bot):
    while True:
        try:
            async with lock:
                a = await current()
                if a and a["last_bidder"] and a["ends_at"] <= db.now():
                    prize = round(a["bank"] * win_share(), 2)
                    await db.execute("UPDATE auctions SET active=0, winner=? WHERE id=?", a["last_bidder"], a["id"])
                    await db.add(a["last_bidder"], "withdraw_bal", prize)
                    await db.add(a["last_bidder"], "profit", prize)
                    await db.log_fee(a["last_bidder"], "auction", round(a["bank"] - prize, 2), f"#{a['id']}")
                    winner = a["last_bidder"]
                else:
                    winner = None
            if winner:
                try:
                    await bot.send_message(winner, f"🏆 Tabriklaymiz! Siz auksion #{a['id']} g'olibisiz!\n💰 {prize}⭐ yechish balansingizga tushdi.")
                except Exception:
                    pass
                if config.AUCTION_CHANNEL_ID:
                    u = await db.get_user(winner)
                    try:
                        await bot.send_message(config.AUCTION_CHANNEL_ID, f"🏆 Auksion #{a['id']} yakunlandi!\nG'olib: {u['name']}\nYutuq: {prize}⭐")
                    except Exception:
                        pass
        except Exception as e:
            print("auction watcher error:", e)
        await asyncio.sleep(10)
