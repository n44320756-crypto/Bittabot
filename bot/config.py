import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_IDS = frozenset(int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x)
ADMIN_IDS = set(OWNER_IDS)   # + bazadagi adminlar (db.load_admins), joyida yangilanadi
DATABASE_URL = os.getenv("DATABASE_URL", "")
SQLITE_PATH = os.getenv("SQLITE_PATH", "bot.db")
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/AuksionRasmiy")
GROUP_URL = os.getenv("GROUP_URL", "https://t.me/AuksionClub")
AUCTION_CHANNEL_ID = os.getenv("AUCTION_CHANNEL_ID", "")  # natijalarni e'lon qilish uchun (ixtiyoriy)

MIN_WITHDRAW = 50
TRANSFER_FEE = 0.05
REINVEST_BONUS = 0.10
CLAN_PRICE = 10
REF_REWARDS = (3, 2, 1)       # 1-, 2-, 3-bosqich referal uchun
REF_DEPOSIT_PERCENT = 0.10    # referal depozitidan 10%
DAILY_BONUS = 30
DAILY_REF_REQ = int(os.getenv("DAILY_REF_REQ", "10"))
AUCTION_MINUTES = 10
AUCTION_WIN_SHARE = 0.90
AUCTION_MAX_STEP = 10
MS_RATE = 100                 # 100 MultiStars = 1 Stars
MINER_LEVELS = 9              # narx = 100*L, soatiga 10*L MultiStars

# Admin panel (Telegram Mini App) va uning API si
# Panel bot bilan bitta Railway servisida turadi, shuning uchun manzili servisning ochiq domeni.
_DOMAIN = os.getenv("RAILWAY_PUBLIC_DOMAIN", "bot-production-a24b2db7.up.railway.app")
PANEL_URL = os.getenv("PANEL_URL", f"https://{_DOMAIN}")   # Mini App manzili (https://...)
PORT = int(os.getenv("PORT", "8080"))           # Railway o'zi beradi
