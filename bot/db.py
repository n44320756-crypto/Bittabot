import re
import time
from . import config

_pg = None
_sq = None


def _pgsql(q: str) -> str:
    n = 0

    def rep(_):
        nonlocal n
        n += 1
        return f"${n}"
    return re.sub(r"\?", rep, q)


async def connect():
    global _pg, _sq
    if config.DATABASE_URL:
        import asyncpg
        _pg = await asyncpg.create_pool(config.DATABASE_URL, min_size=2, max_size=20, command_timeout=15)
        pk = "BIGSERIAL PRIMARY KEY"
    else:
        import aiosqlite
        _sq = await aiosqlite.connect(config.SQLITE_PATH)
        _sq.row_factory = aiosqlite.Row
        await _sq.execute("PRAGMA journal_mode=WAL")
        await _sq.execute("PRAGMA synchronous=NORMAL")
        pk = "INTEGER PRIMARY KEY AUTOINCREMENT"
    for stmt in SCHEMA.format(pk=pk).split(";"):
        if stmt.strip():
            await execute(stmt)
    for stmt in MIGRATIONS:
        try:
            await execute(stmt)
        except Exception:
            pass
    await load_state()


async def execute(q, *a):
    if _pg:
        await _pg.execute(_pgsql(q), *a)
    else:
        await _sq.execute(q, a)
        await _sq.commit()


async def fetch(q, *a):
    if _pg:
        return [dict(r) for r in await _pg.fetch(_pgsql(q), *a)]
    cur = await _sq.execute(q, a)
    rows = await cur.fetchall()
    await _sq.commit()
    return [dict(r) for r in rows]


async def one(q, *a):
    r = await fetch(q, *a)
    return r[0] if r else None


async def val(q, *a):
    r = await one(q, *a)
    return list(r.values())[0] if r else None


def now() -> int:
    return int(time.time())


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id BIGINT PRIMARY KEY,
  name TEXT,
  ref1 BIGINT,
  created_at BIGINT,
  game_bal DOUBLE PRECISION DEFAULT 0,
  withdraw_bal DOUBLE PRECISION DEFAULT 0,
  invest DOUBLE PRECISION DEFAULT 0,
  profit DOUBLE PRECISION DEFAULT 0,
  withdrawn DOUBLE PRECISION DEFAULT 0,
  multistars DOUBLE PRECISION DEFAULT 0,
  ms_collected_at BIGINT DEFAULT 0,
  clan_id BIGINT,
  last_daily BIGINT DEFAULT 0
);
CREATE TABLE IF NOT EXISTS miners (user_id BIGINT, level INTEGER, PRIMARY KEY (user_id, level));
CREATE TABLE IF NOT EXISTS clans (id {pk}, name TEXT, owner BIGINT, created_at BIGINT);
CREATE TABLE IF NOT EXISTS promos (code TEXT PRIMARY KEY, amount DOUBLE PRECISION, uses_left INTEGER);
CREATE TABLE IF NOT EXISTS promo_uses (code TEXT, user_id BIGINT, PRIMARY KEY (code, user_id));
CREATE TABLE IF NOT EXISTS cheques (code TEXT PRIMARY KEY, creator BIGINT, amount DOUBLE PRECISION, used_by BIGINT);
CREATE TABLE IF NOT EXISTS withdrawals (id {pk}, user_id BIGINT, amount DOUBLE PRECISION, status TEXT, created_at BIGINT);
CREATE TABLE IF NOT EXISTS auctions (id {pk}, bank DOUBLE PRECISION DEFAULT 0, last_bidder BIGINT, last_bid DOUBLE PRECISION DEFAULT 0, ends_at BIGINT, active INTEGER DEFAULT 1, winner BIGINT);
CREATE TABLE IF NOT EXISTS game_log (id {pk}, user_id BIGINT, game TEXT, stake DOUBLE PRECISION, win DOUBLE PRECISION, created_at BIGINT);
CREATE TABLE IF NOT EXISTS shop_orders (id {pk}, user_id BIGINT, kind TEXT, item TEXT, target TEXT, price DOUBLE PRECISION, usdt DOUBLE PRECISION, api_order BIGINT, status TEXT, created_at BIGINT);
CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS chats (id BIGINT PRIMARY KEY, title TEXT, type TEXT, username TEXT, members INTEGER DEFAULT 0, active INTEGER DEFAULT 1, is_admin INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0, added_by BIGINT, added_at BIGINT);
CREATE TABLE IF NOT EXISTS commissions (id {pk}, user_id BIGINT, source TEXT, amount DOUBLE PRECISION, note TEXT, created_at BIGINT);
CREATE TABLE IF NOT EXISTS channels (chat_id TEXT PRIMARY KEY, title TEXT, url TEXT, added_at BIGINT);
CREATE TABLE IF NOT EXISTS deposits (id {pk}, user_id BIGINT, amount DOUBLE PRECISION, created_at BIGINT);
CREATE TABLE IF NOT EXISTS admins (id BIGINT PRIMARY KEY, added_by BIGINT, added_at BIGINT);
CREATE TABLE IF NOT EXISTS auction_channels (chat_id TEXT PRIMARY KEY, title TEXT, added_at BIGINT);
CREATE TABLE IF NOT EXISTS game_stats (user_id BIGINT, game TEXT, games INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, bj INTEGER DEFAULT 0, charlie INTEGER DEFAULT 0, PRIMARY KEY (user_id, game))
"""

# Mavjud jadvallarga yangi ustunlar (bor bo'lsa xato jimgina o'tkazib yuboriladi)
MIGRATIONS = [
    "ALTER TABLE users ADD COLUMN banned INTEGER DEFAULT 0",
    "ALTER TABLE withdrawals ADD COLUMN fee DOUBLE PRECISION DEFAULT 0",
    "ALTER TABLE shop_orders ADD COLUMN result TEXT",   # yetkazilgan mahsulot (kod, eSIM, raqam) — JSON
    # tezlik uchun indekslar
    "CREATE INDEX IF NOT EXISTS ix_users_ref1 ON users (ref1)",
    "CREATE INDEX IF NOT EXISTS ix_game_log_user ON game_log (user_id)",
    "CREATE INDEX IF NOT EXISTS ix_game_log_time ON game_log (created_at)",
    "CREATE INDEX IF NOT EXISTS ix_withdrawals_user ON withdrawals (user_id)",
    "CREATE INDEX IF NOT EXISTS ix_withdrawals_status ON withdrawals (status)",
    "CREATE INDEX IF NOT EXISTS ix_commissions_time ON commissions (created_at)",
    "CREATE INDEX IF NOT EXISTS ix_deposits_user ON deposits (user_id)",
    "CREATE INDEX IF NOT EXISTS ix_auctions_active ON auctions (active)",
    "CREATE INDEX IF NOT EXISTS ix_game_stats_game ON game_stats (game)",
]

# ---------- sozlamalar, komissiya, ban ----------
# Komissiya: egasi har bir foydadan fee_rate ulush oladi. Qaysi joydan olinishi fee_* bilan yoqiladi.
DEFAULTS = {
    "fee_rate": "0.15",
    "fee_win": "1",        # o'yin va auksion yutug'idan
    "fee_withdraw": "1",   # yechishdan
    "fee_transfer": "1",   # o'tkazmadan
    "fee_deposit": "0",    # to'ldirishdan
    "min_withdraw": str(config.MIN_WITHDRAW),
    "maintenance": "0",
    "auto_withdraw_off": "0",
    "shop_off": "0",
    "banners_off": "0",     # bot menyularidagi banner-rasmlar
    "shop_markup": "1.15",  # do'kon narxi = tannarx (Stars) x shu koeffitsient
}
SETTINGS = dict(DEFAULTS)
BANNED = set()
CHANNELS = []          # majburiy obuna kanallari: [{chat_id, title, url}]


async def load_state():
    SETTINGS.clear()
    SETTINGS.update(DEFAULTS)
    for row in await fetch("SELECT k, v FROM settings"):
        if row["k"] in DEFAULTS:
            SETTINGS[row["k"]] = row["v"]
    await load_channels()
    await load_admins()
    await load_auction_channels()
    BANNED.clear()
    BANNED.update(r["id"] for r in await fetch("SELECT id FROM users WHERE banned=1"))


AUCTION_CHANNELS = []  # auksion e'lonlari yuboriladigan kanallar: [{chat_id, title}]


async def load_admins():
    """Adminlar = ADMIN_IDS (egalar, o'chirib bo'lmaydi) + bazadagi qo'shilgan adminlar. To'plam joyida yangilanadi."""
    ids = {r["id"] for r in await fetch("SELECT id FROM admins")}
    config.ADMIN_IDS.clear()
    config.ADMIN_IDS.update(config.OWNER_IDS | ids)


async def load_auction_channels():
    AUCTION_CHANNELS[:] = [dict(r) for r in await fetch("SELECT chat_id, title FROM auction_channels ORDER BY added_at")]
    if config.AUCTION_CHANNEL_ID and not any(c["chat_id"] == config.AUCTION_CHANNEL_ID for c in AUCTION_CHANNELS):
        AUCTION_CHANNELS.insert(0, {"chat_id": config.AUCTION_CHANNEL_ID, "title": "ENV kanal"})


async def load_channels():
    CHANNELS[:] = [dict(r) for r in await fetch("SELECT chat_id, title, url FROM channels ORDER BY added_at")]


def num(k) -> float:
    try:
        return float(SETTINGS[k])
    except (KeyError, ValueError):
        return float(DEFAULTS[k])


def flag(k) -> bool:
    return SETTINGS.get(k, "0") == "1"


async def set_setting(k, v):
    assert k in DEFAULTS
    await execute("INSERT INTO settings (k, v) VALUES (?,?) ON CONFLICT (k) DO UPDATE SET v=excluded.v", k, str(v))
    SETTINGS[k] = str(v)


def fee_amount(source, base) -> float:
    """Komissiya miqdori (yozmaydi). source: win | withdraw | transfer | deposit."""
    if base <= 0 or not flag(f"fee_{source}"):
        return 0.0
    return round(base * num("fee_rate"), 2)


async def log_fee(uid, source, amount, note=""):
    if amount and amount > 0:
        await execute("INSERT INTO commissions (user_id, source, amount, note, created_at) VALUES (?,?,?,?,?)",
                      uid, source, float(amount), note, now())


async def set_banned(uid, banned: bool):
    await execute("UPDATE users SET banned=? WHERE id=?", 1 if banned else 0, uid)
    (BANNED.add if banned else BANNED.discard)(uid)



# ---------- foydalanuvchi yordamchilari ----------
async def get_user(uid):
    return await one("SELECT * FROM users WHERE id=?", uid)


async def add(uid, field, amount):
    assert field in ("game_bal", "withdraw_bal", "invest", "profit", "withdrawn", "multistars")
    await execute(f"UPDATE users SET {field}={field}+? WHERE id=?", float(amount), uid)


async def take(uid, field, amount) -> bool:
    """Balansdan bitta so'rovda (atomar) yechadi, yetmasa False."""
    assert field in ("game_bal", "withdraw_bal", "invest", "profit", "withdrawn", "multistars")
    q = f"UPDATE users SET {field}={field}-? WHERE id=? AND {field}+0.000000001>=?"
    if _pg:
        res = await _pg.execute(_pgsql(q), float(amount), uid, float(amount))
        return res.endswith(" 1")
    cur = await _sq.execute(q, (float(amount), uid, float(amount)))
    await _sq.commit()
    return cur.rowcount == 1


async def miner_rate(uid) -> int:
    lv = await fetch("SELECT level FROM miners WHERE user_id=?", uid)
    return sum(10 * r["level"] for r in lv)


async def collect_ms(uid) -> float:
    """Yig'ilmagan MultiStarsni hisoblab balansga qo'shadi."""
    u = await get_user(uid)
    rate = await miner_rate(uid)
    t = now()
    last = u["ms_collected_at"] or t
    earned = rate * (t - last) / 3600 if rate else 0
    await execute("UPDATE users SET multistars=multistars+?, ms_collected_at=? WHERE id=?", earned, t, uid)
    return earned


# ---------- PvP / o'yin statistikasi ----------
async def stat(uid, game, win=False, bj=False, charlie=False):
    if not await one("SELECT user_id FROM game_stats WHERE user_id=? AND game=?", uid, game):
        await execute("INSERT INTO game_stats (user_id, game) VALUES (?,?)", uid, game)
    await execute("UPDATE game_stats SET games=games+1, wins=wins+?, bj=bj+?, charlie=charlie+? WHERE user_id=? AND game=?",
                  int(win), int(bj), int(charlie), uid, game)
