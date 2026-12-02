"""Regression tests for persisted administrators, channels and combined menu media."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiohttp.test_utils import TestClient, TestServer
from aiogram import F

from tests.test_rules import init_data, FakeBot
from bot import api, config, db, media
from bot.h_auction import announce


class AdminAndMediaRules(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await db.connect()
        for table in ("admins", "auction_channels"):
            await db.execute(f"DELETE FROM {table}")
        await db.load_admins()
        await db.load_auction_channels()

    async def asyncTearDown(self):
        await db.execute("DELETE FROM admins")
        await db.execute("DELETE FROM auction_channels")
        await db.load_admins()
        await db.load_auction_channels()
        if db._sq:
            await db._sq.close()
            db._sq = None

    async def test_added_admin_has_full_panel_access_and_other_users_do_not(self):
        dynamic_filter = F.from_user.id.in_(config.ADMIN_IDS)
        event = SimpleNamespace(from_user=SimpleNamespace(id=555))
        async with TestClient(TestServer(api.build(FakeBot()))) as client:
            headers = {"Authorization": "tma " + init_data(555)}
            self.assertEqual((await client.get("/api/stats", headers=headers)).status, 403)
            await db.execute("INSERT INTO admins (id, added_by, added_at) VALUES (?,?,?)", 555, 777, 0)
            await db.load_admins()
            # Reload from persisted rows just as the process does on startup.
            config.ADMIN_IDS.discard(555)
            await db.load_admins()
            self.assertTrue(dynamic_filter.resolve(event))
            for path in ("/api/stats", "/api/users", "/api/settings", "/api/chats", "/api/withdrawals"):
                self.assertEqual((await client.get(path, headers=headers)).status, 200, path)
            await db.execute("DELETE FROM admins WHERE id=?", 555)
            await db.load_admins()
            self.assertFalse(dynamic_filter.resolve(event))
            self.assertEqual((await client.get("/api/stats", headers=headers)).status, 403)
            self.assertIn(777, config.ADMIN_IDS)

    async def test_panel_adds_and_removes_admins_but_never_the_owner(self):
        for uid in (777, 555, 999):
            await db.execute("DELETE FROM users WHERE id=?", uid)
            await db.execute("INSERT INTO users (id, name, created_at) VALUES (?,?,?)", uid, f"u{uid}", 0)
        async with TestClient(TestServer(api.build(FakeBot()))) as client:
            owner = {"Authorization": "tma " + init_data(777)}
            other = {"Authorization": "tma " + init_data(999)}
            url = "/wapi/admin/admins"
            # begona odam admin qo'sha olmaydi
            self.assertEqual((await client.post(url, headers=other, json={"action": "add", "id": "999"})).status, 403)
            self.assertNotIn(999, config.ADMIN_IDS)
            r = await (await client.post(url, headers=owner, json={"action": "add", "id": "555"})).json()
            self.assertIn({"id": 555, "name": "u555", "owner": False}, r["data"]["admins"])
            self.assertEqual((await client.get("/api/stats", headers={"Authorization": "tma " + init_data(555)})).status, 200)
            # asosiy admin o'chirilmaydi, hatto boshqa admin so'rasa ham
            added = {"Authorization": "tma " + init_data(555)}
            self.assertEqual((await client.post(url, headers=added, json={"action": "remove", "id": "777"})).status, 400)
            self.assertIn(777, config.ADMIN_IDS)
            self.assertEqual((await client.post(url, headers=owner, json={"action": "add", "id": "abc"})).status, 400)
            await client.post(url, headers=owner, json={"action": "remove", "id": "555"})
            self.assertNotIn(555, config.ADMIN_IDS)
            self.assertEqual((await client.get(url, headers=added)).status, 403)

    async def test_auction_announcements_reach_all_saved_channels(self):
        for cid in ("-100101", "-100202", "-100303"):
            await db.execute("INSERT INTO auction_channels (chat_id,title,added_at) VALUES (?,?,?)", cid, cid, 0)
        await db.load_auction_channels()
        bot = SimpleNamespace(send_message=AsyncMock(side_effect=[None, RuntimeError("channel unavailable"), None]))
        await announce(bot, "Auction result")
        self.assertEqual([c.args[0] for c in bot.send_message.call_args_list], ["-100101", "-100202", "-100303"])
        await db.execute("DELETE FROM auction_channels WHERE chat_id=?", "-100202")
        await db.load_auction_channels()
        self.assertEqual([c["chat_id"] for c in db.AUCTION_CHANNELS], ["-100101", "-100303"])

    async def test_photo_and_text_are_sent_together(self):
        sent = SimpleNamespace(photo=[SimpleNamespace(file_id="cached")])
        message = SimpleNamespace(chat=SimpleNamespace(type="private"), answer_photo=AsyncMock(return_value=sent), answer=AsyncMock())
        await media.menu(message, "main", "Menu text", parse_mode="HTML")
        self.assertEqual(message.answer_photo.await_args.kwargs["caption"], "Menu text")
        message.answer.assert_not_awaited()

    async def test_photo_button_updates_caption_without_patching_message_class(self):
        message = SimpleNamespace(photo=[object()], edit_caption=AsyncMock(), edit_text=AsyncMock())
        await media.edit_menu(message, "Updated menu")
        self.assertEqual(message.edit_caption.await_args.kwargs["caption"], "Updated menu")
        message.edit_text.assert_not_awaited()
