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

## 📱 Mini App (/app)
Telegram chatidagi **Do‘kon** menyu tugmasi `PANEL_URL/app` ni ochadi (faqat xaridlar; o'yinlar botning o'zida). Admin bo'limi `/admin` menyusidagi **💳 To‘lovlar** va **🛍 Do‘kon boshqaruvi** tugmalaridan (`/app/admin`) ochiladi:
- **Do'kon** — ⭐ Telegram Stars (50/100/250/500/1000), 💎 Premium, 🎮 o'yin donatlari. To'lov yechish balansidan, StarsTG orqali avtomatik.
- **Do'kon (qo'shimcha)** — 🎁 gift card kodlari, 📶 eSIM, 📱 Telegram uchun virtual raqamlar. Kod / o'rnatish ma'lumoti / raqam va SMS kod botga xabar bo'lib keladi va «Buyurtmalarim»da saqlanadi. Berilgan raqam uchun to'lov qaytarilmaydi.
- **Buyurtmalarim** — oxirgi 30 ta buyurtma holati va yetkazilgan ma'lumot.
- **Admin → Kanallar** — majburiy obuna kanallari (bot kanalda admin bo'lishi kerak). Ro'yxat bo'sh bo'lsa obuna talab qilinmaydi.
- **Admin → To'lovlar** — to'ldirishlar, kutilayotgan yechish so'rovlarini tasdiqlash / rad etish.

Bot menyularida (Bosh menyu, Auksion, Kabinet, O'yinlar, Market, Do'kon) banner-rasmlar chiqadi; Admin → Do'kon ichida o'chiriladi. Rasmlar: `bot/webapp/img/`.
- **Admin** (faqat `ADMIN_IDS`) — StarsTG balansi, sotuvlar, narx ustamasi, do'kon va avto-yechishni yoqish/o'chirish.

## Admin
- **/admin** — tugmali tezkor menyu: statistika, yechish so'rovlari, foydalanuvchi (balans, blok, xabar), guruhlar, klanlar, promokod, hammaga xabar, sozlamalar.
- **🖥 To'liq admin panel** — /admin ichidagi tugma Telegram Mini App ni ochadi (faqat `ADMIN_IDS` dagi adminlar kira oladi; kirish Telegram imzosi bilan tekshiriladi).
- **Ulush (komissiya)** — egasi har bir foydadan 15% oladi: o'yin/auksion yutug'i, yechish va o'tkazmalardan. Foiz va qayerdan olinishi Sozlamalarda o'zgartiriladi.
- Eski buyruqlar ham ishlaydi: `/addbal ID miqdor [game|withdraw|ms]`, `/newpromo KOD miqdor soni`, `/reply ID matn`, `/user ID`, `/send`.

## O'zgaruvchilar (Railway → Variables)
| Nomi | Majburiy | Tavsif |
|---|---|---|
| `BOT_TOKEN` | ha | @BotFather bergan token |
| `ADMIN_IDS` | ha | Admin Telegram ID lari, vergul bilan |
| `DATABASE_URL` | tavsiya | Railway PostgreSQL. Bo'lmasa SQLite ishlatiladi (qayta deployda ma'lumot o'chadi) |
| `CHANNEL_URL` | yo'q | Auksion kanali havolasi |
| `GROUP_URL` | yo'q | Guruh havolasi |
| `AUCTION_CHANNEL_ID` | yo'q | Auksion natijalari e'lon qilinadigan kanal ID (bot admin bo'lishi kerak) |
| `PANEL_URL` | yo'q | Admin Mini App manzili (standart: shu servisning Railway domeni) |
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

## Admin panel uchun Railway sozlamasi
Admin panel (`panel/` papkasi) ham, uning API si (`/api/...`) ham shu bot servisidan beriladi, shuning uchun servisga ochiq manzil kerak: Railway → servis → Settings → Networking → **Generate Domain**. Bot `PORT` portida tinglaydi.

## Testlar
```bash
python -m unittest discover -s tests -t .
```
