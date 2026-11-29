from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def reply(rows):
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in r] for r in rows], resize_keyboard=True)


def inline(rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, url=d[4:]) if d.startswith("url:") else InlineKeyboardButton(text=t, callback_data=d)
         for t, d in r] for r in rows])


MAIN = reply([
    ["⭐ Auksion", "👤 Kabinet"],
    ["🔗 Referal", "⚔️ Klan"],
    ["🎮 O'yinlar", "🛒 Market"],
    ["📊 Statistika", "✨ 2-Qism"],
])

PART2 = reply([
    ["🎁 Bonus", "💱 Birja"],
    ["🏆 Konkurs", "📢 Reklama"],
    ["🏠 Asosiy menyu"],
])

CANCEL = inline([[("❌ Bekor qilish", "cancel")]])

KABINET = inline([
    [("⭐ Stars kiritish", "dep"), ("⭐ Stars yechish", "wd")],
    [("⭐ Stars o'tkazish", "tr")],
    [("🎁 Qayta sarmoya bonusi +10% 🎁", "reinv")],
    [("✅ Chek yaratish", "chk")],
    [("🎟 Promokodni aktivlash", "promo")],
    [("💬 Adminga xabar", "msgadm")],
])

DEPOSIT = inline([
    [("⭐ 50", "pay:50"), ("⭐ 100", "pay:100")],
    [("⭐ 250", "pay:250"), ("⭐ 500", "pay:500")],
    [("⭐ 1000", "pay:1000"), ("⭐ 2500", "pay:2500")],
    [("✏️ Boshqa miqdor", "pay:other")],
    [("🎁 NFT Gift orqali to'ldirish", "nft")],
    [("↩️ Orqaga", "kab")],
])

GAMES = inline([
    [("🎫 Lotareya PvP", "pvp"), ("🕵️ Mafiya PvP", "pvp")],
    [("🃏 Blackjack 21 PvP", "pvp")],
    [("✊ Tosh–Qaychi–Qog'oz PvP", "pvp")],
    [("🃏 Blackjack 21 (Bot bilan)", "g:bj")],
    [("🎰 Slot", "g:slot"), ("🔒 Sandiq", "g:chest")],
    [("🎡 Ruletka 5⭐", "g:rl5"), ("🎡 Ruletka 50⭐", "g:rl50")],
    [("🥤 Stakanlar", "g:cups")],
    [("📈 Treydirlik", "g:trade"), ("💎 Xazina qidirish", "g:treasure")],
    [("💣 Minalar maydoni", "g:mines")],
    [("📉 Crash", "g:crash")],
])

STATS = inline([
    [("🆔 Ma'lumot", "faq")],
    [("💰 Top 20 Balanslar", "top:bal")],
    [("💳 Top depozitlar", "top:inv"), ("🏆 Top daromadlar", "top:profit")],
    [("👥 Top referallar", "top:ref"), ("⛏ Top maynerlar", "top:miner")],
    [("💎 Top multistarslar", "top:ms")],
])

FAQ_ITEMS = [
    ("Referal", "referal"), ("Auksion", "auksion"), ("Yechib olish", "yechish"), ("Sarmoya qilish", "sarmoya"),
    ("Promokod", "promokod"), ("Maynerlar", "maynerlar"), ("MultiStars nima?", "ms"), ("Birja — almashtirish", "birja"),
    ("Blackjack 21", "bj"), ("Minalar maydoni", "minalar"), ("O'yinlar", "oyinlar"), ("Klan", "klan"),
    ("Reklama", "reklama"), ("Kunlik bonus", "kunlik"),
]


def faq_kb():
    rows, row = [], []
    for t, k in FAQ_ITEMS:
        row.append((t, f"faq:{k}"))
        if len(row) == 2:
            rows.append(row); row = []
    if row:
        rows.append(row)
    return inline(rows)


BACK_FAQ = inline([[("↩️ Orqaga", "faq")]])
