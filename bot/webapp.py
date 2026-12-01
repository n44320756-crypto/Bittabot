"""Foydalanuvchilar uchun Mini App (/app): o'yinlar, do'kon, buyurtmalar va adminlar uchun do'kon boshqaruvi.
API: /wapi/... — har so'rov Telegram initData bilan (Authorization: tma <initData>)."""
import logging
import random
from pathlib import Path

from aiohttp import web

from . import config, db, starstg
from .api import verify_init_data

APP_DIR = (Path(__file__).resolve().parent / "webapp").resolve()
STAKES = (1, 5, 10, 25, 50, 100)
SLOT = ["🍒", "🍋", "🔔", "⭐", "💎"]


def ok(data=None):
    return web.json_response({"ok": True, "data": data})


def err(msg, status=400):
    return web.json_response({"ok": False, "error": msg}, status=status)


def coin(choice: str, rnd=random):
    """Tanga: to'g'ri topsa x1.9."""
    side = rnd.choice(["heads", "tails"])
    return side, (1.9 if side == choice else 0)


def dice(choice: str, rnd=random):
    """Kubik: 'low' (1-3) yoki 'high' (4-6) x1.9, aniq son ('1'..'6') x5."""
    n = rnd.randint(1, 6)
    if choice in ("low", "high"):
        return n, (1.9 if (n <= 3) == (choice == "low") else 0)
    return n, (5 if str(n) == choice else 0)


def slot(rnd=random):
    """Slot: 3 tasi bir xil x10 (💎💎💎 x20), 2 tasi bir xil x1.5."""
    reels = [rnd.choice(SLOT) for _ in range(3)]
    if len(set(reels)) == 1:
        return reels, (20 if reels[0] == "💎" else 10)
    return reels, (1.5 if len(set(reels)) == 2 else 0)


@web.middleware
async def guard(request, handler):
    if not request.path.startswith("/wapi/"):
        return await handler(request)
    auth = request.headers.get("Authorization", "")
    uid = verify_init_data(auth[4:]) if auth.startswith("tma ") else None
    if uid is None:
        return err("unauthorized", 401)
    u = await db.get_user(uid)
    if not u:
        return err("Avval botda /start bosing", 403)
    if u.get("banned"):
        return err("Bloklangansiz", 403)
    request["uid"] = uid
    try:
        return await handler(request)
    except (ValueError, KeyError, TypeError) as e:
        return err(f"bad_request: {e}")
    except Exception:
        logging.exception("webapp error")
        return err("Server xatosi", 500)


async def jbody(request):
    try:
        b = await request.json()
    except Exception:
        b = {}
    if not isinstance(b, dict):
        raise ValueError("json object kutilgan")
    return b


def _shop_open():
    return starstg.enabled() and not db.flag("shop_off")


async def me(request):
    u = await db.get_user(request["uid"])
    return ok({"id": u["id"], "name": u.get("name"), "game_bal": round(u["game_bal"] or 0, 2),
               "withdraw_bal": round(u["withdraw_bal"] or 0, 2), "admin": request["uid"] in config.ADMIN_IDS,
               "shop_open": _shop_open()})


async def play(request):
    from .h_games import finish
    b = await jbody(request)
    game, stake = b["game"], int(b["stake"])
    if stake not in STAKES:
        raise ValueError("stavka noto'g'ri")
    if game not in ("coin", "dice", "slot"):
        raise ValueError("o'yin noto'g'ri")
    if game == "coin" and b.get("choice") not in ("heads", "tails"):
        raise ValueError("tanlov noto'g'ri")
    if game == "dice" and b.get("choice") not in ("low", "high", "1", "2", "3", "4", "5", "6"):
        raise ValueError("tanlov noto'g'ri")
    uid = request["uid"]
    if not await db.take(uid, "game_bal", stake):
        return err("O'yin balansida mablag' yetarli emas")
    if game == "coin":
        result, mult = coin(b["choice"])
    elif game == "dice":
        result, mult = dice(b["choice"])
    else:
        result, mult = slot()
    win = await finish(uid, "app_" + game, stake, round(stake * mult, 2))
    u = await db.get_user(uid)
    return ok({"result": result, "win": win, "game_bal": round(u["game_bal"] or 0, 2)})


async def catalog(request):
    from . import h_shop
    if not _shop_open():
        return err("Do'kon vaqtincha yopiq", 503)
    await h_shop.usdt_per_star()
    stars = [{"n": n, "price": (await h_shop.stars_price(n))[0]} for n in h_shop.STAR_PACKS]
    prem = [{"months": int(mo), "price": await h_shop.to_stars(float(u))}
            for mo, u in sorted(h_shop._CACHE["premium"].items(), key=lambda x: int(x[0]))]
    games = [{"code": g["code"], "name": g.get("name", g["code"])} for g in await h_shop.games_list()]
    return ok({"stars": stars, "premium": prem, "games": games})


async def game_items(request):
    from . import h_shop
    code = request.match_info["code"]
    st, d = await starstg.call("GET", f"/v1/games/{code}/catalogue")
    if st != 200:
        return err("Bu o'yin hozir mavjud emas", 404)
    g = d.get("game") or {}
    items = [{"name": x["name"], "price": await h_shop.to_stars(float(x["price_usdt"]))}
             for x in (d.get("denominations") or []) if x.get("available", True)]
    return ok({"needs_server": bool(g.get("needs_server")), "notes": g.get("notes"), "items": items})


async def buy(request):
    from . import h_shop
    if not _shop_open():
        return err("Do'kon vaqtincha yopiq", 503)
    b = await jbody(request)
    kind, target = b["kind"], str(b.get("target", "")).strip().lstrip("@")
    if not target or " " in target or len(target) > 64:
        raise ValueError("oluvchi noto'g'ri")
    if kind == "stars":
        n = int(b["item"])
        if n not in h_shop.STAR_PACKS:
            raise ValueError("paket noto'g'ri")
        price, usdt = await h_shop.stars_price(n)
        d = {"kind": "stars", "item": str(n), "price": price, "usdt": usdt, "target": target}
    elif kind == "premium":
        await h_shop.usdt_per_star()
        mo = str(int(b["item"]))
        usdt = float(h_shop._CACHE["premium"][mo])
        d = {"kind": "premium", "item": mo, "price": await h_shop.to_stars(usdt), "usdt": usdt, "target": target}
    elif kind == "game":
        code = str(b["game"])
        st, cat = await starstg.call("GET", f"/v1/games/{code}/catalogue")
        x = next((x for x in (cat.get("denominations") or []) if x["name"] == b["item"] and x.get("available", True)), None)
        if st != 200 or not x:
            raise ValueError("paket topilmadi")
        d = {"kind": "game", "game": code, "item": x["name"], "usdt": float(x["price_usdt"]),
             "price": await h_shop.to_stars(float(x["price_usdt"])), "target": target,
             "server": str(b.get("server") or "").strip() or None}
    else:
        raise ValueError("tur noto'g'ri")
    oid, text = await h_shop.submit(request.app["bot"], request["uid"], d)
    if oid is None:
        return err(text)
    row = await db.one("SELECT status FROM shop_orders WHERE id=?", oid)
    return ok({"id": oid, "status": row["status"] if row else "processing", "message": text})


async def orders(request):
    rows = await db.fetch("SELECT id, kind, item, target, price, status, created_at FROM shop_orders WHERE user_id=? ORDER BY id DESC LIMIT 30",
                          request["uid"])
    return ok([dict(r) for r in rows])


ADMIN_KEYS = ("shop_markup", "shop_off", "auto_withdraw_off")


async def admin(request):
    if request["uid"] not in config.ADMIN_IDS:
        return err("forbidden", 403)
    if request.method == "POST":
        b = await jbody(request)
        for k, v in b.items():
            if k not in ADMIN_KEYS:
                raise ValueError(f"noma'lum: {k}")
            if k == "shop_markup":
                f = float(v)
                if not 1 <= f <= 3:
                    raise ValueError("ustama 1..3 oralig'ida")
                await db.set_setting(k, str(round(f, 3)))
            else:
                await db.set_setting(k, "1" if v in (True, 1, "1", "true") else "0")
    st, bal = await starstg.balance() if starstg.enabled() else (0, {})
    agg = "SELECT COUNT(*) AS n, COALESCE(SUM(price),0) AS s, COALESCE(SUM(usdt),0) AS u FROM shop_orders WHERE status='completed'"
    total = await db.one(agg)
    today = await db.one(agg + " AND created_at>?", db.now() - 86400)
    recent = await db.fetch("SELECT id, user_id, kind, item, target, price, status, created_at FROM shop_orders ORDER BY id DESC LIMIT 20")
    return ok({"starstg": bal if st == 200 else None, "starstg_on": starstg.enabled(),
               "total": dict(total), "today": dict(today), "recent": [dict(r) for r in recent],
               "shop_markup": db.num("shop_markup"), "shop_off": db.flag("shop_off"),
               "auto_withdraw_off": db.flag("auto_withdraw_off")})


async def page(request):
    tail = request.match_info.get("tail", "")
    f = (APP_DIR / tail).resolve()
    if tail and f.is_file() and f.is_relative_to(APP_DIR):
        return web.FileResponse(f, headers={"Cache-Control": "public, max-age=3600"})
    return web.FileResponse(APP_DIR / "index.html", headers={"Cache-Control": "no-cache"})


def mount(app: web.Application):
    """api.build() ichida, umumiy (catch-all) yo'ldan oldin chaqiriladi."""
    app.middlewares.append(guard)
    g, p = app.router.add_get, app.router.add_post
    g("/wapi/me", me)
    p("/wapi/play", play)
    g("/wapi/catalog", catalog)
    g("/wapi/games/{code}", game_items)
    p("/wapi/buy", buy)
    g("/wapi/orders", orders)
    g("/wapi/admin", admin)
    p("/wapi/admin", admin)
    g("/app", page)
    g("/app/{tail:.*}", page)
