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
        _pg = await asyncpg.create_pool(config.DATABASE_URL)
        pk = "BIGSERIAL PRIMARY KEY"
    else:
        import aiosqlite
        _sq = await aiosqlite.connect(config.SQLITE_PATH)
        _sq.row_factory = aiosqlite.Row
        pk = "INTEGER PRIMARY KEY AUTOINCREMENT"
    for stmt in SCHEMA.format(pk=pk).split(";"):
        if stmt.strip():
            await execute(stmt)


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
CREATE TABLE IF NOT EXISTS game_log (id {pk}, user_id BIGINT, game TEXT, stake DOUBLE PRECISION, win DOUBLE PRECISION, created_at BIGINT)
"""


# ---------- foydalanuvchi yordamchilari ----------
async def get_user(uid):
    return await one("SELECT * FROM users WHERE id=?", uid)


async def add(uid, field, amount):
    assert field in ("game_bal", "withdraw_bal", "invest", "profit", "withdrawn", "multistars")
    await execute(f"UPDATE users SET {field}={field}+? WHERE id=?", float(amount), uid)


async def take(uid, field, amount) -> bool:
    """Balansdan yechadi, yetmasa False."""
    u = await get_user(uid)
    if not u or u[field] + 1e-9 < amount:
        return False
    await add(uid, field, -amount)
    return True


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
