"""Ishga tushirish: python -m unittest discover -s tests -t ."""
import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest
from urllib.parse import urlencode

os.environ["BOT_TOKEN"] = "123456:TEST"
os.environ["ADMIN_IDS"] = "777"
os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
os.environ.pop("DATABASE_URL", None)
if os.getenv("TEST_DATABASE_URL"):          # ixtiyoriy: xuddi shu testlarni PostgreSQL da yuritish
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from bot import api, db, services  # noqa: E402
from bot.h_games import finish  # noqa: E402


def init_data(uid, token="123456:TEST", age=0):
    pairs = {"auth_date": str(int(time.time()) - age), "query_id": "q", "user": json.dumps({"id": uid, "first_name": "A"})}
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kw):
        self.sent.append((chat_id, text))


class Rules(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Har bir test o'z event loop'ida ishlaydi, shuning uchun bazaga qayta ulanamiz
        await db.connect()
        for t in ("users", "commissions", "withdrawals", "settings", "game_log"):
            await db.execute(f"DELETE FROM {t}")
        await db.load_state()
        await db.execute("INSERT INTO users (id, name, created_at) VALUES (1, 'Ali', ?)", db.now())

    async def asyncTearDown(self):
        if db._pg:
            await db._pg.close()
            db._pg = None
        else:
            await db._sq.close()

    async def bal(self, field="game_bal"):
        return (await db.get_user(1))[field]

    async def test_owner_takes_15_percent_of_game_profit(self):
        net = await finish(1, "slot", 100, 200)          # foyda 100 -> 15 ulush
        self.assertEqual(net, 185)
        self.assertEqual(await self.bal(), 185)
        self.assertEqual(await db.val("SELECT SUM(amount) AS s FROM commissions WHERE source='win'"), 15)

    async def test_no_fee_when_there_is_no_profit(self):
        self.assertEqual(await finish(1, "bj", 100, 100), 100)   # push: tikilgan pul qaytadi
        self.assertEqual(await finish(1, "slot", 100, 0), 0)
        self.assertIsNone(await db.val("SELECT SUM(amount) AS s FROM commissions"))

    async def test_fee_can_be_switched_off(self):
        await db.set_setting("fee_win", "0")
        self.assertEqual(await finish(1, "slot", 100, 200), 200)

    async def test_withdrawal_pays_85_percent_and_reject_refunds_all(self):
        self.assertEqual(db.fee_amount("withdraw", 100), 15)
        bot = FakeBot()
        for wid in (1, 2):
            await db.execute("INSERT INTO withdrawals (id, user_id, amount, status, created_at, fee) VALUES (?,1,100,'pending',?,15)", wid, db.now())
        await services.decide_withdrawal(bot, 1, True)
        self.assertEqual(await self.bal("withdrawn"), 85)
        self.assertEqual(await db.val("SELECT SUM(amount) AS s FROM commissions WHERE source='withdraw'"), 15)
        self.assertIsNone(await services.decide_withdrawal(bot, 1, True))      # ikki marta to'lab bo'lmaydi
        await services.decide_withdrawal(bot, 2, False)
        self.assertEqual(await self.bal("withdraw_bal"), 100)

    async def test_deposits_are_not_cut_by_default(self):
        self.assertEqual(db.fee_amount("deposit", 100), 0)

    async def test_panel_is_admin_only(self):
        self.assertEqual(api.verify_init_data(init_data(777)), 777)
        self.assertIsNone(api.verify_init_data(init_data(777, token="999:FAKE")))   # soxta imzo
        self.assertIsNone(api.verify_init_data(init_data(777, age=3 * 86400)))      # eskirgan
        async with TestClient(TestServer(api.build(FakeBot()))) as c:
            self.assertEqual((await c.get("/api/stats")).status, 401)
            self.assertEqual((await c.get("/api/stats", headers={"Authorization": "tma " + init_data(5)})).status, 403)
            h = {"Authorization": "tma " + init_data(777)}
            for path in ("/api/stats", "/api/users?q=al", "/api/users/1", "/api/withdrawals", "/api/chats", "/api/clans",
                         "/api/promos", "/api/commissions", "/api/settings", "/api/broadcast"):
                res = await c.get(path, headers=h)
                self.assertEqual(res.status, 200, path)
            res = await c.post("/api/settings", headers=h, json={"fee_rate": 0.9})
            self.assertEqual(res.status, 400)
            res = await c.post("/api/users/1", headers=h, json={"action": "ban"})
            self.assertEqual(res.status, 200)
            self.assertIn(1, db.BANNED)
            res = await c.post("/api/users/1", headers=h, json={"action": "balance", "kind": "game", "amount": 50})
            self.assertEqual(await self.bal(), 50)

    async def test_panel_files_are_served_by_the_bot(self):
        async with TestClient(TestServer(api.build(FakeBot()))) as c:
            for path in ("/", "/users/5", "/settings"):                 # panel sahifalari: parolsiz ochiladi
                res = await c.get(path)
                self.assertEqual(res.status, 200, path)
                self.assertIn("Bittabot Admin", await res.text())
            self.assertEqual((await c.get("/assets/yoq.js")).status, 404)
            res = await c.get("/%2e%2e/bot/config.py")                   # papkadan tashqariga chiqib bo'lmaydi
            self.assertNotIn("BOT_TOKEN", await res.text())
            self.assertEqual((await c.get("/api/stats")).status, 401)    # ma'lumot baribir faqat adminga


if __name__ == "__main__":
    unittest.main()
