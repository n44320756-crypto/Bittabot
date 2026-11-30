"""Bot menyusi ham, Mini App API ham ishlatadigan umumiy admin amallari."""
import asyncio

from . import db, starstg

FIELDS = {"game": "game_bal", "withdraw": "withdraw_bal", "ms": "multistars"}
_wd_lock = asyncio.Lock()
BROADCAST = {"running": False, "sent": 0, "failed": 0, "total": 0, "target": ""}


def fmt(x):
    return f"{(x or 0):.2f}"


async def _notify(bot, uid, text):
    try:
        await bot.send_message(uid, text)
        return True
    except Exception:
        return False


async def decide_withdrawal(bot, wid: int, ok: bool):
    """So'rovni to'langan/rad etilgan qiladi. Allaqachon ko'rilgan bo'lsa None."""
    async with _wd_lock:
        w = await db.one("SELECT * FROM withdrawals WHERE id=?", wid)
        if not w or w["status"] != "pending":
            return None
        await db.execute("UPDATE withdrawals SET status=? WHERE id=?", "paid" if ok else "rejected", wid)
        fee = w.get("fee") or 0
        if ok:
            payout = w["amount"] - fee
            await db.add(w["user_id"], "withdrawn", payout)
            await db.log_fee(w["user_id"], "withdraw", fee, f"#{wid}")
            msg = f"✅ {fmt(payout)}⭐ yechish so'rovingiz to'landi!"
        else:
            await db.add(w["user_id"], "withdraw_bal", w["amount"])
            msg = f"❌ {fmt(w['amount'])}⭐ yechish so'rovingiz rad etildi, mablag' qaytarildi."
    await _notify(bot, w["user_id"], msg)
    return w


async def auto_pay_withdrawal(bot, wid: int, username: str | None):
    """StarsTG orqali avtomatik to'lash. True = to'landi; str = sabab (admin qo'lda ko'radi); None = o'chiq."""
    if not starstg.enabled() or db.flag("auto_withdraw_off"):
        return None
    if not username:
        return "foydalanuvchida @username yo'q"
    w = await db.one("SELECT * FROM withdrawals WHERE id=?", wid)
    payout = int((w["amount"] or 0) - (w.get("fee") or 0))
    if payout < 50:
        return "50⭐ dan kam (API minimumi)"
    ok, d = await starstg.send_stars(username, payout, f"bittabot-wd-{wid}")
    if not ok:
        return str(d.get("error") or d.get("message") or d)[:200]
    await decide_withdrawal(bot, wid, True)
    return True


async def adjust_balance(bot, uid: int, kind: str, amount: float, notify=True) -> bool:
    if kind not in FIELDS or not await db.get_user(uid):
        return False
    await db.add(uid, FIELDS[kind], amount)
    if notify:
        unit = "💎" if kind == "ms" else "⭐"
        sign = "qo'shildi" if amount >= 0 else "ayirildi"
        await _notify(bot, uid, f"💰 Balansingiz{'ga' if amount >= 0 else 'dan'} {fmt(abs(amount))}{unit} {sign} (admin).")
    return True


async def target_ids(target: str):
    if target == "chats":
        return [r["id"] for r in await db.fetch("SELECT id FROM chats WHERE active=1 AND blocked=0")]
    return [r["id"] for r in await db.fetch("SELECT id FROM users WHERE banned IS NULL OR banned=0")]


async def broadcast(bot, target: str, text: str = None, message=None):
    """Hammaga yuboradi: text (Mini App) yoki nusxa ko'chiriladigan xabar (bot menyusi)."""
    ids = await target_ids(target)
    BROADCAST.update(running=True, sent=0, failed=0, total=len(ids), target=target)
    try:
        for i in ids:
            try:
                if message is not None:
                    await message.copy_to(i)
                else:
                    await bot.send_message(i, text)
                BROADCAST["sent"] += 1
            except Exception:
                BROADCAST["failed"] += 1
            await asyncio.sleep(0.05)
    finally:
        BROADCAST["running"] = False
    return BROADCAST["sent"]


async def delete_clan(cid: int):
    await db.execute("UPDATE users SET clan_id=NULL WHERE clan_id=?", cid)
    await db.execute("DELETE FROM clans WHERE id=?", cid)


async def stats() -> dict:
    t0 = db.now() - 86400
    v = db.val
    by_source = await db.fetch("SELECT source, COALESCE(SUM(amount),0) AS total, COUNT(*) AS n FROM commissions GROUP BY source")
    return {
        "users": await v("SELECT COUNT(*) AS c FROM users"),
        "users_today": await v("SELECT COUNT(*) AS c FROM users WHERE created_at>?", t0),
        "banned": await v("SELECT COUNT(*) AS c FROM users WHERE banned=1"),
        "invest": await v("SELECT COALESCE(SUM(invest),0) AS s FROM users"),
        "withdrawn": await v("SELECT COALESCE(SUM(withdrawn),0) AS s FROM users"),
        "game_bal": await v("SELECT COALESCE(SUM(game_bal),0) AS s FROM users"),
        "withdraw_bal": await v("SELECT COALESCE(SUM(withdraw_bal),0) AS s FROM users"),
        "pending_count": await v("SELECT COUNT(*) AS c FROM withdrawals WHERE status='pending'"),
        "pending_sum": await v("SELECT COALESCE(SUM(amount),0) AS s FROM withdrawals WHERE status='pending'"),
        "chats": await v("SELECT COUNT(*) AS c FROM chats WHERE active=1"),
        "clans": await v("SELECT COUNT(*) AS c FROM clans"),
        "fee_total": await v("SELECT COALESCE(SUM(amount),0) AS s FROM commissions"),
        "fee_today": await v("SELECT COALESCE(SUM(amount),0) AS s FROM commissions WHERE created_at>?", t0),
        "fee_by_source": by_source,
        "games_today": await db.one("SELECT COUNT(*) AS n, COALESCE(SUM(stake),0) AS stake, COALESCE(SUM(win),0) AS win FROM game_log WHERE created_at>?", t0),
        "auction": await db.one("SELECT id, bank, last_bid, ends_at FROM auctions WHERE active=1 ORDER BY id DESC LIMIT 1"),
        "fee_rate": db.num("fee_rate"),
        "maintenance": db.flag("maintenance"),
    }
