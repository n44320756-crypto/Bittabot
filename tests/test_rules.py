"""Ishga tushirish: python -m unittest discover -s tests -t ."""
import os
import tempfile
import unittest

os.environ["BOT_TOKEN"] = "123456:TEST"
os.environ["ADMIN_IDS"] = "777"
os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
os.environ.pop("DATABASE_URL", None)
if os.getenv("TEST_DATABASE_URL"):          # ixtiyoriy: xuddi shu testlarni PostgreSQL da yuritish
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from bot import db, services  # noqa: E402
from bot.h_games import finish  # noqa: E402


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



if __name__ == "__main__":
    unittest.main()
