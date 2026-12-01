"""Mini App (admin panel) uchun HTTP API.

Kirish: har bir so'rov Telegram Mini App bergan initData bilan keladi
(Authorization: tma <initData>). Imzo bot tokeni bilan tekshiriladi va
foydalanuvchi ADMIN_IDS ichida bo'lishi shart — alohida parol yo'q.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import time
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web

from . import config, db, services

MAX_AGE = 24 * 3600
# Yig'ilgan admin panel (Mini App) fayllari: `bun run build:railway` shu papkaga yozadi.
PANEL_DIR = (Path(__file__).resolve().parent.parent / "panel").resolve()
CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Authorization, Content-Type",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Max-Age": "86400",
}


def verify_init_data(init_data: str, token: str = None, now: float = None):
    """Telegram imzosini tekshiradi; to'g'ri bo'lsa foydalanuvchi ID sini qaytaradi, aks holda None."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
        got = pairs.pop("hash")
        check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
        secret = hmac.new(b"WebAppData", (token or config.BOT_TOKEN).encode(), hashlib.sha256).digest()
        want = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want, got):
            return None
        if (now or time.time()) - int(pairs["auth_date"]) > MAX_AGE:
            return None
        return int(json.loads(pairs["user"])["id"])
    except Exception:
        return None


def ok(data=None, status=200):
    return web.json_response({"ok": True, "data": data}, status=status, headers=CORS)


def err(message, status=400):
    return web.json_response({"ok": False, "error": message}, status=status, headers=CORS)


@web.middleware
async def guard(request: web.Request, handler):
    if request.method == "OPTIONS":
        return web.Response(status=204, headers=CORS)
    if not request.path.startswith("/api/"):
        return await handler(request)      # panel fayllari ochiq; ma'lumot faqat /api/ ortida
    auth = request.headers.get("Authorization", "")
    uid = verify_init_data(auth[4:]) if auth.startswith("tma ") else None
    if uid is None:
        return err("unauthorized", 401)
    if uid not in config.ADMIN_IDS:
        return err("forbidden", 403)
    request["admin"] = uid
    try:
        return await handler(request)
    except web.HTTPException as e:
        return err(e.reason or "error", e.status)
    except (ValueError, KeyError, TypeError) as e:
        return err(f"bad_request: {e}", 400)
    except Exception:
        logging.exception("admin api error")
        return err("server_error", 500)


async def body(request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("json object kutilgan")
    return data


def days(rows, n=14):
    """Kunlik qatorlarni oxirgi n kun uchun to'ldiradi."""
    today = db.now() // 86400
    m = {int(r["d"]): float(r["s"] or 0) for r in rows}
    return [{"day": d * 86400, "value": round(m.get(d, 0), 2)} for d in range(today - n + 1, today + 1)]


# ---------------- handlers ----------------
async def me(request):
    return ok({"id": request["admin"]})


async def stats(request):
    s = await services.stats()
    t0 = (db.now() // 86400 - 13) * 86400
    s["fee_days"] = days(await db.fetch("SELECT created_at/86400 AS d, SUM(amount) AS s FROM commissions WHERE created_at>=? GROUP BY created_at/86400", t0))
    s["user_days"] = days(await db.fetch("SELECT created_at/86400 AS d, COUNT(*) AS s FROM users WHERE created_at>=? GROUP BY created_at/86400", t0))
    s["deposit_days"] = days(await db.fetch("SELECT created_at/86400 AS d, SUM(amount) AS s FROM deposits WHERE created_at>=? GROUP BY created_at/86400", t0))
    s["games"] = await db.fetch("SELECT game, COUNT(*) AS n, COALESCE(SUM(stake),0) AS stake, COALESCE(SUM(win),0) AS win FROM game_log GROUP BY game ORDER BY n DESC")
    return ok(s)


SORTS = {"new": "created_at DESC", "balance": "game_bal DESC", "withdraw": "withdraw_bal DESC", "invest": "invest DESC", "profit": "profit DESC"}


async def users(request):
    q = request.query.get("q", "").strip()
    order = SORTS.get(request.query.get("sort", "new"), SORTS["new"])
    offset = max(0, int(request.query.get("offset", "0")))
    where, args = "", []
    if q:
        where = "WHERE LOWER(name) LIKE ? OR CAST(id AS TEXT) LIKE ?"
        args = [f"%{q.lower()}%", f"{q}%"]
    if request.query.get("banned") == "1":
        where = (where + " AND " if where else "WHERE ") + "banned=1"
    rows = await db.fetch(f"SELECT id, name, game_bal, withdraw_bal, invest, profit, withdrawn, multistars, created_at, banned FROM users {where} ORDER BY {order} LIMIT 30 OFFSET {offset}", *args)
    total = await db.val(f"SELECT COUNT(*) AS c FROM users {where}", *args)
    return ok({"rows": rows, "total": total})


async def user(request):
    uid = int(request.match_info["id"])
    u = await db.get_user(uid)
    if not u:
        return err("not_found", 404)
    clan = await db.one("SELECT id, name FROM clans WHERE id=?", u["clan_id"]) if u["clan_id"] else None
    inviter = await db.one("SELECT id, name FROM users WHERE id=?", u["ref1"]) if u["ref1"] else None
    return ok({
        "user": u, "clan": clan, "inviter": inviter,
        "refs": await db.val("SELECT COUNT(*) AS c FROM users WHERE ref1=?", uid),
        "miners": [r["level"] for r in await db.fetch("SELECT level FROM miners WHERE user_id=? ORDER BY level", uid)],
        "fees": await db.val("SELECT COALESCE(SUM(amount),0) AS s FROM commissions WHERE user_id=?", uid),
        "games": await db.fetch("SELECT game, stake, win, created_at FROM game_log WHERE user_id=? ORDER BY id DESC LIMIT 15", uid),
        "withdrawals": await db.fetch("SELECT id, amount, fee, status, created_at FROM withdrawals WHERE user_id=? ORDER BY id DESC LIMIT 15", uid),
    })


async def user_action(request):
    uid = int(request.match_info["id"])
    if not await db.get_user(uid):
        return err("not_found", 404)
    b = await body(request)
    action, bot = b.get("action"), request.app["bot"]
    if action == "balance":
        amount = float(b["amount"])
        if amount == 0 or abs(amount) > 10_000_000:
            return err("bad_amount")
        if not await services.adjust_balance(bot, uid, str(b.get("kind")), amount, notify=bool(b.get("notify", True))):
            return err("bad_kind")
    elif action in ("ban", "unban"):
        if uid in config.ADMIN_IDS:
            return err("is_admin")
        await db.set_banned(uid, action == "ban")
    elif action == "message":
        text = str(b.get("text", "")).strip()
        if not text:
            return err("empty_text")
        try:
            await bot.send_message(uid, f"📩 Admin xabari:\n\n{text[:3500]}")
        except Exception:
            return err("send_failed")
    else:
        return err("bad_action")
    return ok()


async def withdrawals(request):
    status = request.query.get("status", "pending")
    if status not in ("pending", "paid", "rejected"):
        return err("bad_status")
    rows = await db.fetch("SELECT w.id, w.user_id, w.amount, w.fee, w.status, w.created_at, u.name FROM withdrawals w "
                          "LEFT JOIN users u ON u.id=w.user_id WHERE w.status=? ORDER BY w.id DESC LIMIT 100", status)
    return ok(rows)


async def withdrawal_action(request):
    b = await body(request)
    if b.get("action") not in ("pay", "reject"):
        return err("bad_action")
    w = await services.decide_withdrawal(request.app["bot"], int(request.match_info["id"]), b["action"] == "pay")
    return ok() if w else err("already_decided", 409)


async def chats(request):
    return ok(await db.fetch("SELECT * FROM chats ORDER BY active DESC, members DESC, added_at DESC LIMIT 300"))


async def chat_action(request):
    cid = int(request.match_info["id"])
    c = await db.one("SELECT * FROM chats WHERE id=?", cid)
    if not c:
        return err("not_found", 404)
    b = await body(request)
    action, bot = b.get("action"), request.app["bot"]
    if action in ("leave", "block"):
        if action == "block":
            await db.execute("UPDATE chats SET blocked=1 WHERE id=?", cid)
        try:
            await bot.leave_chat(cid)
        except Exception:
            pass
        await db.execute("UPDATE chats SET active=0 WHERE id=?", cid)
    elif action == "unblock":
        await db.execute("UPDATE chats SET blocked=0 WHERE id=?", cid)
    elif action == "message":
        text = str(b.get("text", "")).strip()
        if not text:
            return err("empty_text")
        try:
            await bot.send_message(cid, text[:4000])
        except Exception:
            return err("send_failed")
    elif action == "refresh":
        try:
            n = await bot.get_chat_member_count(cid)
            await db.execute("UPDATE chats SET members=? WHERE id=?", n, cid)
        except Exception:
            return err("unavailable")
    else:
        return err("bad_action")
    return ok()


async def clans(request):
    rows = await db.fetch("SELECT c.id, c.name, c.owner, c.created_at, o.name AS owner_name, "
                          "(SELECT COUNT(*) FROM users u WHERE u.clan_id=c.id) AS members, "
                          "(SELECT COALESCE(SUM(10*m.level),0) FROM miners m JOIN users u2 ON u2.id=m.user_id WHERE u2.clan_id=c.id) AS power "
                          "FROM clans c LEFT JOIN users o ON o.id=c.owner ORDER BY members DESC LIMIT 300")
    return ok(rows)


async def clan_action(request):
    cid = int(request.match_info["id"])
    if not await db.one("SELECT id FROM clans WHERE id=?", cid):
        return err("not_found", 404)
    b = await body(request)
    if b.get("action") == "delete":
        await services.delete_clan(cid)
    elif b.get("action") == "rename":
        name = str(b.get("name", "")).strip()[:30]
        if len(name) < 2:
            return err("bad_name")
        await db.execute("UPDATE clans SET name=? WHERE id=?", name, cid)
    else:
        return err("bad_action")
    return ok()


async def promos(request):
    return ok(await db.fetch("SELECT p.code, p.amount, p.uses_left, (SELECT COUNT(*) FROM promo_uses x WHERE x.code=p.code) AS used FROM promos p ORDER BY p.code"))


async def promo_action(request):
    b = await body(request)
    code = str(b.get("code", "")).strip()
    if not code or len(code) > 40 or " " in code:
        return err("bad_code")
    if b.get("action") == "delete":
        await db.execute("DELETE FROM promos WHERE code=?", code)
        return ok()
    amount, uses = float(b["amount"]), int(b["uses"])
    if amount <= 0 or uses <= 0:
        return err("bad_amount")
    if await db.one("SELECT code FROM promos WHERE code=?", code):
        return err("exists", 409)
    await db.execute("INSERT INTO promos (code, amount, uses_left) VALUES (?,?,?)", code, amount, uses)
    return ok()


async def broadcast_status(request):
    return ok(services.BROADCAST)


async def broadcast(request):
    b = await body(request)
    text, target = str(b.get("text", "")).strip(), b.get("target", "users")
    if not text or target not in ("users", "chats"):
        return err("bad_request")
    if services.BROADCAST["running"]:
        return err("busy", 409)
    asyncio.create_task(services.broadcast(request.app["bot"], target, text=text[:4000]))
    return ok({"total": len(await services.target_ids(target))})


async def commissions(request):
    return ok({
        "total": await db.val("SELECT COALESCE(SUM(amount),0) AS s FROM commissions"),
        "by_source": await db.fetch("SELECT source, COALESCE(SUM(amount),0) AS total, COUNT(*) AS n FROM commissions GROUP BY source ORDER BY total DESC"),
        "recent": await db.fetch("SELECT c.id, c.user_id, c.source, c.amount, c.note, c.created_at, u.name FROM commissions c "
                                 "LEFT JOIN users u ON u.id=c.user_id ORDER BY c.id DESC LIMIT 100"),
    })


def clean_setting(k, v):
    if k not in db.DEFAULTS:
        raise ValueError(f"noma'lum sozlama: {k}")
    if k == "fee_rate":
        f = float(v)
        if not 0 <= f <= 0.5:
            raise ValueError("fee_rate 0..0.5 oralig'ida bo'lishi kerak")
        return str(round(f, 4))
    if k == "min_withdraw":
        n = int(float(v))
        if n < 1:
            raise ValueError("min_withdraw kamida 1")
        return str(n)
    return "1" if v in (True, 1, "1", "true") else "0"


async def settings(request):
    return ok(dict(db.SETTINGS))


async def settings_update(request):
    b = await body(request)
    cleaned = {k: clean_setting(k, v) for k, v in b.items()}
    for k, v in cleaned.items():
        await db.set_setting(k, v)
    return ok(dict(db.SETTINGS))


async def panel(request):
    """Admin panel (Mini App) fayllarini beradi; noma'lum yo'llar uchun panelning bosh sahifasi."""
    if request.path == "/healthz":
        return ok({"service": "bittabot-admin"})
    f = (PANEL_DIR / request.match_info.get("tail", "")).resolve()
    if f.is_file() and f.is_relative_to(PANEL_DIR):
        cache = "public, max-age=31536000, immutable" if "assets" in f.relative_to(PANEL_DIR).parts else "no-cache"
        return web.FileResponse(f, headers={"Cache-Control": cache})
    index = PANEL_DIR / "index.html"
    if request.path.startswith("/assets/") or not index.is_file():
        return web.Response(status=404, text="Topilmadi")
    return web.FileResponse(index, headers={"Cache-Control": "no-cache"})


def build(bot) -> web.Application:
    app = web.Application(middlewares=[guard])
    app["bot"] = bot
    g, p = app.router.add_get, app.router.add_post
    g("/api/me", me)
    g("/api/stats", stats)
    g("/api/users", users)
    g(r"/api/users/{id:-?\d+}", user)
    p(r"/api/users/{id:-?\d+}", user_action)
    g("/api/withdrawals", withdrawals)
    p(r"/api/withdrawals/{id:\d+}", withdrawal_action)
    g("/api/chats", chats)
    p(r"/api/chats/{id:-?\d+}", chat_action)
    g("/api/clans", clans)
    p(r"/api/clans/{id:\d+}", clan_action)
    g("/api/promos", promos)
    p("/api/promos", promo_action)
    g("/api/broadcast", broadcast_status)
    p("/api/broadcast", broadcast)
    g("/api/commissions", commissions)
    g("/api/settings", settings)
    p("/api/settings", settings_update)
    from . import webapp
    webapp.mount(app)
    app.router.add_route("OPTIONS", "/{tail:.*}", me)
    g("/{tail:.*}", panel)
    return app
