"""🛍 Do'kon: Telegram Premium va o'yin donatlari (StarsTG API orqali).
To'lov foydalanuvchining yechish balansidan (⭐). Narx = jonli USDT tannarx / usdt_per_star x shop_markup."""
import asyncio
import html
import json
import math

from aiogram import Router, F, Bot
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

from . import db, kb, starstg, config

r = Router()
_CACHE = {}


class Sh(StatesGroup):
    username = State()
    player = State()
    server = State()


def fmt(x):
    return f"{(x or 0):.0f}"


async def usdt_per_star() -> float:
    if "ups" not in _CACHE:
        st, d = await starstg.call("GET", "/v1/pricing")
        _CACHE["ups"] = float(((d or {}).get("stars") or {}).get("usdt_per_star") or 0.0153)
        _CACHE["premium"] = ((d or {}).get("premium") or {}).get("usdt") or {"3": 12, "6": 16, "12": 29}
    return _CACHE["ups"]


async def to_stars(usdt: float) -> int:
    return math.ceil(usdt / await usdt_per_star() * db.num("shop_markup"))


async def guard(c: CallbackQuery) -> bool:
    if not starstg.enabled() or db.flag("shop_off"):
        await c.answer("🛠 Do'kon vaqtincha yopiq.", show_alert=True)
        return False
    return True


STAR_PACKS = (50, 100, 250, 500, 1000)

SHOP_KB = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="📱 Mini App (o'yinlar + do'kon)", web_app=WebAppInfo(url=config.PANEL_URL.rstrip("/") + "/app"))],
    [InlineKeyboardButton(text="⭐ Telegram Stars", callback_data="sh:stars")],
    [InlineKeyboardButton(text="💎 Telegram Premium", callback_data="sh:prem")],
    [InlineKeyboardButton(text="🎮 O'yin donatlari", callback_data="sh:games:0")],
    [InlineKeyboardButton(text="📦 Buyurtmalarim", callback_data="sh:my")],
])


@r.message(F.text == "🛍 Do'kon")
async def shop(m: Message, state: FSMContext):
    await state.clear()
    u = await db.get_user(m.from_user.id)
    from .media import banner
    await banner(m, "shop")
    await m.answer("🛍 <b>DO'KON</b>\n\n⭐ Telegram Stars — 50…1000 ta\n💎 Telegram Premium — 3/6/12 oy\n🎮 99+ o'yin: PUBG UC, Free Fire, Mobile Legends va boshqalar\n\n"
                   f"💳 To'lov yechish balansidan: <b>{fmt(u['withdraw_bal'] if u else 0)}⭐</b>\n⚡ Avtomatik yetkazish, xatoda pul qaytadi.",
                   reply_markup=SHOP_KB, parse_mode="HTML")


@r.callback_query(F.data == "sh:home")
async def shop_home(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text("🛍 <b>DO'KON</b>\n\nBo'limni tanlang:", reply_markup=SHOP_KB, parse_mode="HTML")


async def stars_price(n: int) -> tuple[int, float]:
    """(narx ⭐, tannarx USDT) — n ta Stars uchun."""
    usdt = round(n * await usdt_per_star(), 4)
    return await to_stars(usdt), usdt


# ---------- Stars ----------
@r.callback_query(F.data == "sh:stars")
async def stars(c: CallbackQuery):
    if not await guard(c):
        return
    rows = [[(f"⭐ {n} Stars — {(await stars_price(n))[0]}⭐", f"sh:st:{n}")] for n in STAR_PACKS]
    await c.message.edit_text("⭐ <b>TELEGRAM STARS</b>\n\nPaketni tanlang:", reply_markup=kb.inline(rows + [[("↩️ Orqaga", "sh:home")]]),
                              parse_mode="HTML")


@r.callback_query(F.data.startswith("sh:st:"))
async def stars_pick(c: CallbackQuery, state: FSMContext):
    n = int(c.data.split(":")[2])
    if n not in STAR_PACKS:
        return await c.answer("Noto'g'ri paket.", show_alert=True)
    price, usdt = await stars_price(n)
    await state.set_state(Sh.username)
    await state.update_data(kind="stars", item=str(n), price=price, usdt=usdt)
    me = c.from_user.username
    rows = ([[(f"👤 O'zimga (@{me})", "sh:me")]] if me else []) + [[("❌ Bekor qilish", "sh:home")]]
    await c.message.edit_text(f"⭐ {n} Stars — <b>{price}⭐</b>\n\nKimga? @username yozing yoki o'zingizni tanlang:",
                              reply_markup=kb.inline(rows), parse_mode="HTML")


# ---------- Premium ----------
@r.callback_query(F.data == "sh:prem")
async def prem(c: CallbackQuery):
    if not await guard(c):
        return
    await usdt_per_star()
    rows = [[(f"💎 {mo} oy — {await to_stars(float(_CACHE['premium'].get(str(mo), 0)))}⭐", f"sh:pm:{mo}")] for mo in (3, 6, 12)
            if str(mo) in _CACHE["premium"]]
    await c.message.edit_text("💎 <b>TELEGRAM PREMIUM</b>\n\nMuddatni tanlang:", reply_markup=kb.inline(rows + [[("↩️ Orqaga", "sh:home")]]),
                              parse_mode="HTML")


@r.callback_query(F.data.startswith("sh:pm:"))
async def prem_pick(c: CallbackQuery, state: FSMContext):
    mo = int(c.data.split(":")[2])
    price = await to_stars(float(_CACHE["premium"][str(mo)]))
    await state.set_state(Sh.username)
    await state.update_data(kind="premium", item=str(mo), price=price, usdt=float(_CACHE["premium"][str(mo)]))
    me = c.from_user.username
    rows = ([[(f"👤 O'zimga (@{me})", f"sh:me")]] if me else []) + [[("❌ Bekor qilish", "sh:home")]]
    await c.message.edit_text(f"💎 Premium {mo} oy — <b>{price}⭐</b>\n\nKimga? @username yozing yoki o'zingizni tanlang:",
                              reply_markup=kb.inline(rows), parse_mode="HTML")


@r.callback_query(StateFilter(Sh.username), F.data == "sh:me")
async def prem_me(c: CallbackQuery, state: FSMContext, bot: Bot):
    await state.update_data(target=c.from_user.username)
    await confirm(c.message, state, edit=True)


@r.message(Sh.username)
async def prem_user(m: Message, state: FSMContext):
    t = (m.text or "").strip().lstrip("@")
    if not t or " " in t or len(t) < 4:
        return await m.answer("❗ To'g'ri @username yozing.")
    await state.update_data(target=t)
    await confirm(m, state)


# ---------- O'yinlar ----------
async def games_list():
    if "games" not in _CACHE:
        st, d = await starstg.call("GET", "/v1/games")
        _CACHE["games"] = [g for g in (d.get("games") or []) if g.get("code")]
    return _CACHE["games"]


@r.callback_query(F.data.startswith("sh:games:"))
async def games(c: CallbackQuery):
    if not await guard(c):
        return
    page = int(c.data.split(":")[2])
    gs = await games_list()
    if not gs:
        return await c.answer("O'yinlar ro'yxati hozir mavjud emas.", show_alert=True)
    per = 16
    chunk = gs[page * per:(page + 1) * per]
    rows = [[(f"🎮 {g['name'][:28]}", f"sh:g:{g['code']}") for g in chunk[i:i + 2]] for i in range(0, len(chunk), 2)]
    nav = []
    if page > 0:
        nav.append(("⬅️", f"sh:games:{page - 1}"))
    nav.append((f"{page + 1}/{math.ceil(len(gs) / per)}", "noop"))
    if (page + 1) * per < len(gs):
        nav.append(("➡️", f"sh:games:{page + 1}"))
    await c.message.edit_text("🎮 <b>O'YIN DONATLARI</b>\n\nO'yinni tanlang:", reply_markup=kb.inline(rows + [nav, [("↩️ Orqaga", "sh:home")]]),
                              parse_mode="HTML")


@r.callback_query(F.data.startswith("sh:g:"))
async def game(c: CallbackQuery, state: FSMContext):
    code = c.data[5:]
    st, d = await starstg.call("GET", f"/v1/games/{code}/catalogue?include_unavailable=1")
    if st != 200:
        return await c.answer("Bu o'yin hozir mavjud emas.", show_alert=True)
    dens = d.get("denominations") or []
    g = d.get("game") or {}
    await state.update_data(game=code, needs_server=bool(g.get("needs_server")), dens={str(i): x for i, x in enumerate(dens)})
    rows = []
    for i, x in enumerate(dens[:40]):
        label = f"{x['name'][:26]} — {await to_stars(float(x['price_usdt']))}⭐" if x.get("available", True) else f"🚫 {x['name'][:26]} (tugagan)"
        rows.append([(label, f"sh:d:{i}" if x.get("available", True) else "noop")])
    note = f"\n\nℹ️ {g['notes'][:300]}" if g.get("notes") else ""
    await c.message.edit_text(f"🎮 <b>{code}</b> — paketni tanlang:{note}", reply_markup=kb.inline(rows + [[("↩️ O'yinlar", "sh:games:0")]]),
                              parse_mode="HTML")


@r.callback_query(F.data.startswith("sh:d:"))
async def den(c: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    x = (data.get("dens") or {}).get(c.data[5:])
    if not x:
        return await c.answer("Qaytadan tanlang.", show_alert=True)
    await state.update_data(kind="game", item=x["name"], usdt=float(x["price_usdt"]), price=await to_stars(float(x["price_usdt"])))
    await state.set_state(Sh.player)
    await c.message.edit_text(f"🎮 {data['game']} · {x['name']}\n\n🆔 O'yinchi ID raqamingizni yozing:", reply_markup=kb.inline([[("❌ Bekor qilish", "sh:home")]]))


@r.message(Sh.player)
async def player(m: Message, state: FSMContext):
    pid = (m.text or "").strip()
    if not pid or len(pid) > 64:
        return await m.answer("❗ To'g'ri ID yozing.")
    await state.update_data(target=pid)
    if (await state.get_data()).get("needs_server"):
        await state.set_state(Sh.server)
        return await m.answer("🌐 Server (zone) ID ni yozing:")
    await check_and_confirm(m, state)


@r.message(Sh.server)
async def server(m: Message, state: FSMContext):
    await state.update_data(server=(m.text or "").strip())
    await check_and_confirm(m, state)


async def check_and_confirm(m: Message, state: FSMContext):
    d = await state.get_data()
    body = {"player_id": d["target"]}
    if d.get("server"):
        body["server_id"] = d["server"]
    st, res = await starstg.call("POST", f"/v1/games/{d['game']}/check-player", body)
    if st == 200 and res.get("player_name"):
        await state.update_data(player_name=res["player_name"])
    elif st in (400, 404):
        return await m.answer(f"❌ O'yinchi topilmadi: {res.get('error', '')[:150]}\nIDni qayta yozing.")
    await confirm(m, state)


# ---------- Tasdiqlash va buyurtma ----------
async def confirm(msg: Message, state: FSMContext, edit=False):
    d = await state.get_data()
    who = f"@{d['target']}" if d["kind"] in ("premium", "stars") else f"{d['target']}" + (f" ({d['player_name']})" if d.get("player_name") else "")
    what = {"premium": f"💎 Premium {d['item']} oy", "stars": f"⭐ {d['item']} Stars"}.get(d["kind"]) or f"🎮 {d['game']} · {d['item']}"
    text = f"🧾 <b>Buyurtmani tasdiqlang</b>\n\n{what}\n👤 Oluvchi: {who}\n💰 Narx: <b>{d['price']}⭐</b>\n\n⚠️ Noto'g'ri ma'lumotga yuborilgan mahsulot qaytarilmaydi."
    markup = kb.inline([[("✅ Tasdiqlash", "sh:ok"), ("❌ Bekor", "sh:home")]])
    if edit:
        await msg.edit_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await msg.answer(text, reply_markup=markup, parse_mode="HTML")


@r.callback_query(F.data == "sh:ok")
async def place(c: CallbackQuery, state: FSMContext, bot: Bot):
    d = await state.get_data()
    if not d.get("kind"):
        return await c.answer("Buyurtma eskirgan, qaytadan boshlang.", show_alert=True)
    await state.clear()
    await c.message.edit_text("⏳ Buyurtma bajarilmoqda...")
    oid, text = await submit(bot, c.from_user.id, d)
    if text:
        await c.message.edit_text(text)


STATUS_PATH = {"game": "/v1/games/orders/{}", "giftcard": "/v1/giftcards/orders/{}", "esim": "/v1/esim/orders/{}",
               "number": "/v1/numbers/orders/{}"}
DELIVERED = ("giftcard", "esim", "number")     # natijasi (kod, o'rnatish ma'lumoti, raqam) saqlanadigan turlar


def delivery(kind: str, res: dict):
    """StarsTG javobidan xaridorga beriladigan ma'lumotni ajratadi (yo'q bo'lsa None)."""
    if kind == "giftcard":
        codes = [str(c) for c in (res.get("codes") or []) if c]
        return {"codes": codes} if codes else None
    if kind == "esim":
        e = res.get("esim") or {}
        out = {k: e[k] for k in ("iccid", "qr_code_text", "smdp_address", "matching_id", "ios_install_url", "android_install_url") if e.get(k)}
        return out or None
    if kind == "number":
        out = {k: res[k] for k in ("phone", "code", "password") if res.get(k)}
        return out or None
    return None


def delivery_text(kind: str, result: dict) -> str:
    """Yetkazilgan mahsulot matni (HTML)."""
    e = lambda v: html.escape(str(v))
    if kind == "giftcard":
        return "🎁 Kod:\n" + "\n".join(f"<code>{e(c)}</code>" for c in result.get("codes", []))
    if kind == "esim":
        t = "📶 eSIM o'rnatish ma'lumoti:"
        if result.get("qr_code_text"):
            t += f"\nQR/LPA: <code>{e(result['qr_code_text'])}</code>"
        if result.get("smdp_address"):
            t += f"\nSM-DP+: <code>{e(result['smdp_address'])}</code>"
        if result.get("matching_id"):
            t += f"\nKod: <code>{e(result['matching_id'])}</code>"
        if result.get("ios_install_url"):
            t += f"\n🍏 iPhone: {e(result['ios_install_url'])}"
        if result.get("android_install_url"):
            t += f"\n🤖 Android: {e(result['android_install_url'])}"
        return t
    if kind == "number":
        t = f"📱 Raqam: <code>{e(result.get('phone', ''))}</code>"
        if result.get("code"):
            t += f"\n🔑 SMS kod: <code>{e(result['code'])}</code>"
        if result.get("password"):
            t += f"\n🔒 Parol (2FA): <code>{e(result['password'])}</code>"
        return t
    return ""


def should_refund(kind: str, res: dict) -> bool:
    """Bajarilmagan buyurtmada pul qaytariladimi. Berilgan raqam uchun pul qaytmaydi (StarsTG ham qaytarmaydi)."""
    if kind == "number":
        return res.get("refunded") is True or (res.get("refunded") is None and not res.get("phone"))
    return True


async def submit(bot, uid, d):
    """Buyurtmani yaratadi va StarsTG ga yuboradi. (order_id | None, foydalanuvchiga matn | None) qaytaradi.
    d: kind (stars|premium|game|giftcard|esim|number), item, target, price, usdt, [game, server, category, card_id, package_id, country]."""
    price, kind = d["price"], d["kind"]
    if not await db.take(uid, "withdraw_bal", price):
        return None, f"❌ Yechish balansingizda {price}⭐ yetarli emas."
    item = f"{d['game']}:{d['item']}" if kind == "game" else d["item"]
    oid = await db.val("INSERT INTO shop_orders (user_id, kind, item, target, price, usdt, status, created_at) VALUES (?,?,?,?,?,?,?,?) RETURNING id",
                       uid, kind, item, d["target"], price, d["usdt"], "processing", db.now())
    key = f"bittabot-shop-{oid}"
    if kind == "stars":
        good, res = await starstg.send_stars(d["target"], int(d["item"]), key)
        st = 200 if good else res.get("http", 400)
        if good and res.get("status") in (None, "completed"):
            res = {**res, "status": "completed"}
    elif kind == "premium":
        st, res = await starstg.call("POST", "/v1/premium", {"username": d["target"], "months": int(d["item"]), "idempotency_key": key})
    elif kind == "giftcard":
        st, res = await starstg.call("POST", f"/v1/giftcards/{d['category']}/order", {"card_id": d["card_id"], "quantity": 1, "idempotency_key": key}, timeout=60)
    elif kind == "esim":
        st, res = await starstg.call("POST", "/v1/esim/order", {"package_id": d["package_id"], "idempotency_key": key}, timeout=60)
    elif kind == "number":
        st, res = await starstg.call("POST", f"/v1/numbers/{d['country']}/order", {"idempotency_key": key}, timeout=60)
    else:
        body = {"denomination": d["item"], "player_id": d["target"], "idempotency_key": key}
        if d.get("server"):
            body["server_id"] = d["server"]
        st, res = await starstg.call("POST", f"/v1/games/{d['game']}/order", body, timeout=60)
    await db.execute("UPDATE shop_orders SET api_order=? WHERE id=?", res.get("order_id"), oid)
    status = res.get("status")
    if kind in DELIVERED and st in (200, 201, 202) and status in ("completed", "processing") and res.get("order_id"):
        got = delivery(kind, res)
        if got:   # raqam darhol beriladi — SMS kod keyin keladi
            await db.execute("UPDATE shop_orders SET result=? WHERE id=?", json.dumps(got, ensure_ascii=False), oid)
        asyncio.create_task(poll(bot, oid, uid, price, res["order_id"], kind=kind, first=0))
        if kind == "number" and got:
            text = f"⏳ Buyurtma #{oid}\n" + delivery_text(kind, got) + "\n\nTelegram'da shu raqam bilan kiring — SMS kod kelishi bilan yuboraman."
            try:
                await bot.send_message(uid, text, parse_mode="HTML")
            except Exception:
                pass
            return oid, f"⏳ Raqam berildi: {got.get('phone', '')}. SMS kodni botga yuboraman."
        return oid, f"⏳ Buyurtma #{oid} tayyorlanmoqda, natijani botga yuboraman."
    if st in (200, 201) and status == "completed":
        await finish(bot, oid, uid, price, True)
        return oid, None
    if st in (200, 201, 202) and status == "processing":
        asyncio.create_task(poll(bot, oid, uid, price, res.get("order_id"), kind=kind))
        return oid, f"⏳ Buyurtma #{oid} qabul qilindi, 1–5 daqiqada yetkaziladi. Natijani xabar qilaman."
    if st == 0:  # timeout: pul qaytarilmaydi, holat kuzatiladi
        asyncio.create_task(poll(bot, oid, uid, price, None, key=key, kind=kind))
        return oid, f"⏳ Buyurtma #{oid} tekshirilmoqda."
    await finish(bot, oid, uid, price, False, res.get("error") or res.get("error_code"))
    return oid, None


async def poll(bot, oid, uid, price, api_order, key=None, kind="game", first=5):
    path = STATUS_PATH.get(kind, "/v1/orders/{}")
    tries = 420 if kind == "number" else 120      # raqamda SMS kod uzoqroq kutiladi
    for i in range(tries):
        await asyncio.sleep(first if i == 0 else 5)
        if not api_order:
            continue
        st, res = await starstg.call("GET", path.format(api_order))
        s = res.get("status")
        if s == "completed":
            return await finish(bot, oid, uid, price, True, result=delivery(kind, res))
        if s in ("failed", "refunded", "cancelled"):
            return await finish(bot, oid, uid, price, False, res.get("error") or res.get("number_status"),
                                result=delivery(kind, res), refund=should_refund(kind, res))
    for a in config.ADMIN_IDS:
        try:
            await bot.send_message(a, f"⚠️ Do'kon buyurtmasi #{oid} uzoq vaqt javobsiz — qo'lda tekshiring.")
        except Exception:
            pass


async def finish(bot, oid, uid, price, ok, err=None, result=None, refund=True):
    row = await db.one("SELECT status, kind FROM shop_orders WHERE id=?", oid)
    if not row or row["status"] != "processing":
        return
    await db.execute("UPDATE shop_orders SET status=? WHERE id=?", "completed" if ok else "failed", oid)
    if result:
        await db.execute("UPDATE shop_orders SET result=? WHERE id=?", json.dumps(result, ensure_ascii=False), oid)
    if ok:
        text = f"✅ Buyurtma #{oid} yetkazildi! Rahmat 🎉"
        if result:
            text += "\n\n" + delivery_text(row["kind"], result)
    elif refund:
        await db.add(uid, "withdraw_bal", price)
        text = f"❌ Buyurtma #{oid} bajarilmadi, {price}⭐ qaytarildi." + (f"\nSabab: {html.escape(str(err)[:150])}" if err else "")
    else:
        text = f"❌ Buyurtma #{oid} yakunlanmadi (SMS kod kelmadi). Berilgan raqam uchun to'lov qaytarilmaydi."
    try:
        await bot.send_message(uid, text, parse_mode="HTML")
    except Exception:
        pass


@r.callback_query(F.data == "sh:my")
async def my(c: CallbackQuery):
    rows = await db.fetch("SELECT id, kind, item, price, status FROM shop_orders WHERE user_id=? ORDER BY id DESC LIMIT 10", c.from_user.id)
    icon = {"completed": "✅", "failed": "❌", "processing": "⏳"}
    t = "\n".join(f"{icon.get(x['status'], '•')} #{x['id']} {x['item']} — {fmt(x['price'])}⭐" for x in rows) or "Hali buyurtma yo'q."
    await c.message.edit_text(f"📦 <b>Buyurtmalarim</b>\n\n{t}", reply_markup=kb.inline([[("↩️ Orqaga", "sh:home")]]), parse_mode="HTML")


@r.callback_query(F.data == "noop")
async def noop(c: CallbackQuery):
    await c.answer()
