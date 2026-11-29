# Bittabot — Auksion Telegram bot

Telegram Stars bilan ishlaydigan auksion va o'yinlar boti (aiogram 3, Python 3.11).

## Bo'limlar
- **⭐ Auksion** — garov tikish, keyingi garov oldingisidan maksimal 10⭐ ko'p, 10 daqiqa hech kim tikmasa oxirgi garovchi bankning 90% ini yutadi. Keyingi auksion avtomatik boshlanadi.
- **👤 Kabinet** — balanslar, Telegram Stars orqali avtomatik to'ldirish, NFT Gift orqali to'ldirish, yechish (min 50⭐, admin tasdiqlaydi), o'tkazma (5% komissiya), qayta sarmoya +10%, chek yaratish, promokod, adminga xabar.
- **🔗 Referal** — 3 bosqichli mukofot (3⭐/2⭐/1⭐) + referal depozitidan 10%.
- **⚔️ Klan** — klan yaratish (10⭐), taklif havolasi, klanlar reytingi.
- **🎮 O'yinlar** — Blackjack 21 (bot bilan), Slot, Sandiq, Ruletka 5⭐/50⭐, Stakanlar, Treydirlik, Xazina qidirish, Minalar maydoni, Crash. PvP o'yinlar "tez orada".
- **🛒 Market** — 9 darajali maynerlar (100⭐…900⭐, soatiga 10…90 💎 MultiStars).
- **📊 Statistika** — loyiha statistikasi, FAQ, top ro'yxatlar.
- **✨ 2-Qism** — kunlik bonus, Birja (100💎 = 1⭐), konkurs, pullik reklama tarqatish.

## Admin buyruqlari
`/admin`, `/addbal ID miqdor [game|withdraw|ms]`, `/newpromo KOD miqdor soni`, `/reply ID matn`, `/user ID`, `/send` (xabarga reply qilib — hammaga yuborish).

## O'zgaruvchilar (Railway → Variables)
| Nomi | Majburiy | Tavsif |
|---|---|---|
| `BOT_TOKEN` | ha | @BotFather bergan token |
| `ADMIN_IDS` | ha | Admin Telegram ID lari, vergul bilan |
| `DATABASE_URL` | tavsiya | Railway PostgreSQL. Bo'lmasa SQLite ishlatiladi (qayta deployda ma'lumot o'chadi) |
| `CHANNEL_URL` | yo'q | Auksion kanali havolasi |
| `GROUP_URL` | yo'q | Guruh havolasi |
| `AUCTION_CHANNEL_ID` | yo'q | Auksion natijalari e'lon qilinadigan kanal ID (bot admin bo'lishi kerak) |
| `DAILY_REF_REQ` | yo'q | Kunlik bonus uchun 24 soatda kerakli referal soni (standart 10) |

## Railway'ga joylash
1. Railway → New Project → Deploy from GitHub repo → shu repo.
2. Project ichida **+ New → Database → PostgreSQL** qo'shing, bot servisiga `DATABASE_URL = ${{Postgres.DATABASE_URL}}` qo'shing.
3. `BOT_TOKEN` va `ADMIN_IDS` ni Variables ga yozing. Bot o'zi ishga tushadi (`python -m bot.main`).

## Lokal ishga tushirish
```bash
pip install -r requirements.txt
BOT_TOKEN=... ADMIN_IDS=123 python -m bot.main
```
