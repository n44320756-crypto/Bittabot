"""Foydalanuvchilar uchun Mini App (/app): xaridlar va buyurtmalar; alohida admin boshqaruvi.
API: /wapi/... — har so'rov Telegram initData bilan (Authorization: tma <initData>)."""
import json
import logging
import time
from pathlib import Path

from aiohttp import web

from . import config, db, services, starstg
from .api import verify_init_data

APP_DIR = (Path(__file__).resolve().parent / "webapp").resolve()


def ok(data=None):
    return web.json_response({"ok": True, "data": data})


def err(msg, status=400):
    return web.json_response({"ok": False, "error": msg}, status=status)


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
    except web.HTTPForbidden:
        return err("forbidden", 403)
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
               "withdraw_bal": round(u["withdraw_bal"] or 0, 2), "admin": request["uid"] in config.ADMIN_IDS, "owner": request["uid"] in config.OWNER_IDS,
               "shop_open": _shop_open()})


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


_TTL = {}


async def cached(key, ttl, path):
    """StarsTG GET javobini qisqa muddat keshlaydi (narx va zaxira tez o'zgaradi)."""
    hit = _TTL.get(key)
    if hit and hit[0] > time.time():
        return 200, hit[1]
    st, d = await starstg.call("GET", path)
    if st == 200:
        _TTL[key] = (time.time() + ttl, d)
    return st, d


async def giftcards(request):
    if not _shop_open():
        return err("Do'kon vaqtincha yopiq", 503)
    st, d = await cached("gc", 600, "/v1/giftcards")
    if st != 200:
        return err("Gift cardlar hozir mavjud emas", 503)
    return ok([{"id": g["category_id"], "name": g.get("name") or g["category_id"], "notes": g.get("notes")} for g in d.get("giftcards") or []])


async def giftcard_items(request):
    from . import h_shop
    cat = request.match_info["cat"]
    st, d = await cached(f"gc:{cat}", 60, f"/v1/giftcards/{cat}/catalogue")
    if st != 200:
        return err("Bu brend hozir mavjud emas", 404)
    return ok([{"card_id": x["card_id"], "name": x.get("name") or x["card_id"], "stock": x.get("stock", 0),
                "price": await h_shop.to_stars(float(x["price_usdt"]))}
               for x in d.get("denominations") or [] if (x.get("stock") or 0) >= max(1, x.get("min_quantity") or 1)])


async def numbers(request):
    from . import h_shop
    if not _shop_open():
        return err("Do'kon vaqtincha yopiq", 503)
    st, d = await cached("num", 60, "/v1/numbers?in_stock=1")
    if st != 200:
        return err("Raqamlar hozir mavjud emas", 503)
    return ok({"timeout_min": d.get("code_timeout_min"),
               "countries": [{"country": x["country"], "name": x.get("name") or x["country"], "flag": x.get("flag") or "", "stock": x.get("stock", 0),
                              "price": await h_shop.to_stars(float(x["price_usdt"]))} for x in d.get("countries") or [] if (x.get("stock") or 0) > 0]})


async def esim(request):
    from . import h_shop
    if not _shop_open():
        return err("Do'kon vaqtincha yopiq", 503)
    st, d = await cached("esim", 600, "/v1/esim/countries")
    if st != 200:
        return err("eSIM hozir mavjud emas", 503)
    return ok([{"code": x["code"], "name": x.get("name") or x["code"], "flag": x.get("flag") or "🌍",
                "from": await h_shop.to_stars(float(x.get("from_price_usdt") or 0))} for x in d.get("destinations") or []])


async def esim_packages(request):
    from . import h_shop
    code = request.match_info["code"]
    st, d = await cached(f"esim:{code}", 300, f"/v1/esim/countries/{code}/packages")
    if st != 200:
        return err("Bu yo'nalish hozir mavjud emas", 404)
    return ok([{"package_id": x["package_id"], "name": x.get("name") or x["package_id"], "days": x.get("days"), "data_gb": x.get("data_gb"),
                "unlimited": bool(x.get("unlimited")), "voice": x.get("type") == "data_voice_sms",
                "price": await h_shop.to_stars(float(x["price_usdt"]))} for x in d.get("packages") or []])


async def buy(request):
    from . import h_shop
    if not _shop_open():
        return err("Do'kon vaqtincha yopiq", 503)
    b = await jbody(request)
    kind, target = b["kind"], str(b.get("target", "")).strip().lstrip("@")
    if kind in ("stars", "premium", "game") and (not target or " " in target or len(target) > 64):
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
    elif kind == "giftcard":
        cat = str(b["category"])
        st, d0 = await starstg.call("GET", f"/v1/giftcards/{cat}/catalogue")      # narx va zaxira — keshsiz, xarid oldidan
        x = next((x for x in (d0.get("denominations") or []) if x["card_id"] == b["card_id"]), None)
        if st != 200 or not x:
            raise ValueError("nominal topilmadi")
        if (x.get("stock") or 0) < 1:
            return err("Bu nominal tugagan")
        usdt = float(x["price_usdt"])
        d = {"kind": "giftcard", "category": cat, "card_id": x["card_id"], "item": f"{cat}: {x.get('name') or x['card_id']}"[:120],
             "target": "kod", "usdt": usdt, "price": await h_shop.to_stars(usdt)}
    elif kind == "esim":
        code = str(b["code"])
        st, d0 = await starstg.call("GET", f"/v1/esim/countries/{code}/packages")
        x = next((x for x in (d0.get("packages") or []) if x["package_id"] == b["package_id"]), None)
        if st != 200 or not x:
            raise ValueError("paket topilmadi")
        usdt = float(x["price_usdt"])
        dest = (d0.get("destination") or {}).get("name") or code
        d = {"kind": "esim", "package_id": x["package_id"], "item": f"{dest}: {x.get('name') or x['package_id']}"[:120],
             "target": "eSIM", "usdt": usdt, "price": await h_shop.to_stars(usdt)}
    elif kind == "number":
        country = str(b["country"])
        st, d0 = await starstg.call("GET", "/v1/numbers?in_stock=1")
        x = next((x for x in (d0.get("countries") or []) if x["country"] == country), None)
        if st != 200 or not x or (x.get("stock") or 0) < 1:
            return err("Bu davlat raqamlari tugagan")
        usdt = float(x["price_usdt"])
        d = {"kind": "number", "country": country, "item": f"{x.get('flag') or ''} {x.get('name') or country}".strip()[:120],
             "target": "raqam", "usdt": usdt, "price": await h_shop.to_stars(usdt)}
    else:
        raise ValueError("tur noto'g'ri")
    oid, text = await h_shop.submit(request.app["bot"], request["uid"], d)
    if oid is None:
        return err(text)
    row = await db.one("SELECT status FROM shop_orders WHERE id=?", oid)
    return ok({"id": oid, "status": row["status"] if row else "processing", "message": text})


def _with_result(row):
    r = dict(row)
    try:
        r["result"] = json.loads(r["result"]) if r.get("result") else None
    except (ValueError, TypeError):
        r["result"] = None
    return r


async def orders(request):
    rows = await db.fetch("SELECT id, kind, item, target, price, status, created_at, result FROM shop_orders WHERE user_id=? ORDER BY id DESC LIMIT 30",
                          request["uid"])
    return ok([_with_result(r) for r in rows])


ADMIN_KEYS = ("shop_markup", "shop_off", "auto_withdraw_off", "banners_off")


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
               "auto_withdraw_off": db.flag("auto_withdraw_off"), "banners_off": db.flag("banners_off")})


def _admin_only(request):
    if request["uid"] not in config.ADMIN_IDS:
        raise web.HTTPForbidden()


def channel_ref(text: str) -> str:
    """Admin yozgan kanalni Telegram chat_id ko'rinishiga keltiradi: @nom, t.me/nom yoki -100... ID."""
    t = str(text or "").strip()
    for pre in ("https://t.me/", "http://t.me/", "t.me/"):
        if t.lower().startswith(pre):
            t = t[len(pre):]
    t = t.strip("/ ")
    if not t or " " in t or t.startswith("+"):
        raise ValueError("kanal @username yoki ID bo'lishi kerak")
    if t.lstrip("-").isdigit():
        return t
    return "@" + t.lstrip("@")


async def admin_channels(request):
    _admin_only(request)
    note = None
    if request.method == "POST":
        b = await jbody(request)
        bot = request.app["bot"]
        if b.get("action") == "remove":
            await db.execute("DELETE FROM channels WHERE chat_id=?", str(b["chat_id"]))
        else:
            ref = channel_ref(b.get("chat"))
            try:
                chat = await bot.get_chat(ref)
            except Exception:
                return err("Kanal topilmadi. Botni kanalga admin qilib qo'shing va qayta urining.")
            url = f"https://t.me/{chat.username}" if chat.username else (chat.invite_link or "")
            if not url:
                try:
                    url = await bot.export_chat_invite_link(chat.id)
                except Exception:
                    return err("Yopiq kanal uchun bot admin bo'lishi va havola yarata olishi kerak.")
            try:
                me = await bot.get_chat_member(chat.id, bot.id)
                if me.status not in ("administrator", "creator"):
                    note = "Bot bu kanalda admin emas — a'zolikni tekshira olmaydi. Botni admin qiling."
            except Exception:
                note = "Bot bu kanalda admin emas — a'zolikni tekshira olmaydi. Botni admin qiling."
            await db.execute("DELETE FROM channels WHERE chat_id=?", str(chat.id))
            await db.execute("INSERT INTO channels (chat_id, title, url, added_at) VALUES (?,?,?,?)", str(chat.id), chat.title or ref, url, db.now())
        await db.load_channels()
    return ok({"channels": list(db.CHANNELS), "note": note})


async def admin_payments(request):
    _admin_only(request)
    if request.method == "POST":
        b = await jbody(request)
        if await services.decide_withdrawal(request.app["bot"], int(b["id"]), bool(b["ok"])) is None:
            return err("So'rov allaqachon ko'rib chiqilgan")
    t0 = db.now() - 86400
    dep = "SELECT COUNT(*) AS n, COALESCE(SUM(amount),0) AS s FROM deposits"
    wd = "SELECT COUNT(*) AS n, COALESCE(SUM(amount),0) AS s FROM withdrawals WHERE status='paid'"
    deposits = await db.fetch("SELECT d.id, d.user_id, d.amount, d.created_at, u.name FROM deposits d LEFT JOIN users u ON u.id=d.user_id ORDER BY d.id DESC LIMIT 30")
    pending = await db.fetch("SELECT w.id, w.user_id, w.amount, w.fee, w.created_at, u.name FROM withdrawals w LEFT JOIN users u ON u.id=w.user_id "
                             "WHERE w.status='pending' ORDER BY w.id LIMIT 50")
    return ok({"dep_total": dict(await db.one(dep)), "dep_today": dict(await db.one(dep + " WHERE created_at>?", t0)),
               "wd_total": dict(await db.one(wd)), "wd_today": dict(await db.one(wd + " AND created_at>?", t0)),
               "deposits": [dict(r) for r in deposits], "pending": [dict(r) for r in pending]})


async def admin_list():
    """Adminlar ro'yxati: asosiylari (server sozlamasidagi) o'chirilmaydi."""
    out = []
    for uid in sorted(config.ADMIN_IDS):
        u = await db.get_user(uid)
        out.append({"id": uid, "name": (u or {}).get("name") or "", "owner": uid in config.OWNER_IDS})
    return out


def admin_id(text) -> int:
    t = str(text or "").strip()
    if not t.isdigit() or not 1 <= int(t) < 10 ** 15:
        raise ValueError("Telegram ID faqat raqamlardan iborat bo'ladi")
    return int(t)


async def admin_admins(request):
    _admin_only(request)
    note = None
    if request.method == "POST":
        b = await jbody(request)
        uid = admin_id(b.get("id"))
        if b.get("action") == "remove":
            if uid in config.OWNER_IDS:
                return err("Asosiy adminni o'chirib bo'lmaydi")
            await db.execute("DELETE FROM admins WHERE id=?", uid)
            await db.load_admins()
        else:
            if uid in config.ADMIN_IDS:
                return err("Bu foydalanuvchi allaqachon admin")
            await db.execute("INSERT INTO admins (id, added_by, added_at) VALUES (?,?,?)", uid, request["uid"], db.now())
            await db.load_admins()
            try:
                await request.app["bot"].send_message(uid, "👮 Siz admin etib tayinlandingiz. Boshqaruv: /admin")
            except Exception:
                note = "Admin qo'shildi, lekin unga xabar yetmadi — u botga /start bosishi kerak."
    return ok({"admins": await admin_list(), "note": note})


async def admin_auction(request):
    """Auksion e'lonlari chiqadigan kanallar."""
    _admin_only(request)
    if request.method == "POST":
        b = await jbody(request)
        bot = request.app["bot"]
        if b.get("action") == "remove":
            cid = str(b["chat_id"])
            if cid == config.AUCTION_CHANNEL_ID:
                return err("Bu kanal server sozlamasida berilgan, bu yerdan o'chmaydi")
            await db.execute("DELETE FROM auction_channels WHERE chat_id=?", cid)
        else:
            ref = channel_ref(b.get("chat"))
            try:
                chat = await bot.get_chat(int(ref) if ref.lstrip("-").isdigit() else ref)
                me = await bot.get_chat_member(chat.id, bot.id)
            except Exception:
                return err("Kanal topilmadi. Avval botni kanalga admin qilib qo'shing.")
            if chat.type != "channel":
                return err("Faqat kanal qo'shish mumkin")
            if me.status not in ("administrator", "creator") or getattr(me, "can_post_messages", True) is False:
                return err("Bot bu kanalda admin emas yoki xabar yoza olmaydi")
            await db.execute("DELETE FROM auction_channels WHERE chat_id=?", str(chat.id))
            await db.execute("INSERT INTO auction_channels (chat_id, title, added_at) VALUES (?,?,?)", str(chat.id), chat.title or "", db.now())
        await db.load_auction_channels()
    return ok({"channels": [dict(c, fixed=c["chat_id"] == config.AUCTION_CHANNEL_ID) for c in db.AUCTION_CHANNELS]})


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
    g("/wapi/catalog", catalog)
    g("/wapi/games/{code}", game_items)
    p("/wapi/buy", buy)
    g("/wapi/orders", orders)
    g("/wapi/giftcards", giftcards)
    g("/wapi/giftcards/{cat}", giftcard_items)
    g("/wapi/numbers", numbers)
    g("/wapi/esim", esim)
    g("/wapi/esim/{code}", esim_packages)
    g("/wapi/admin/channels", admin_channels)
    p("/wapi/admin/channels", admin_channels)
    g("/wapi/admin/payments", admin_payments)
    p("/wapi/admin/payments", admin_payments)
    g("/wapi/admin/admins", admin_admins)
    p("/wapi/admin/admins", admin_admins)
    g("/wapi/admin/auction", admin_auction)
    p("/wapi/admin/auction", admin_auction)
    g("/wapi/admin", admin)
    p("/wapi/admin", admin)
    g("/app", page)
    g("/app/{tail:.*}", page)
