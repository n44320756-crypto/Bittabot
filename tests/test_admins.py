"""Regression tests for persisted administrators, channels and combined menu media."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram import F

from tests.test_rules import FakeBot
from bot import config, db, media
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

    async def test_added_admin_retains_bot_access_after_reload_and_removal(self):
        dynamic_filter = F.from_user.id.in_(config.ADMIN_IDS)
        event = SimpleNamespace(from_user=SimpleNamespace(id=555))
        self.assertFalse(dynamic_filter.resolve(event))
        await db.execute("INSERT INTO admins (id, added_by, added_at) VALUES (?,?,?)", 555, 777, 0)
        await db.load_admins()
        config.ADMIN_IDS.discard(555)
        await db.load_admins()
        self.assertTrue(dynamic_filter.resolve(event))
        await db.execute("DELETE FROM admins WHERE id=?", 555)
        await db.load_admins()
        self.assertFalse(dynamic_filter.resolve(event))
        self.assertIn(777, config.ADMIN_IDS)

    async def test_bot_admin_handlers_add_and_remove_admin_but_not_owner(self):
        from bot.h_admin import admin_add, admin_del
        state = SimpleNamespace(clear=AsyncMock())
        message = SimpleNamespace(forward_origin=None, text="555", from_user=SimpleNamespace(id=777), answer=AsyncMock())
        await admin_add(message, state, FakeBot())
        self.assertIn(555, config.ADMIN_IDS)
        callback = SimpleNamespace(data="adm:adel:777", answer=AsyncMock(), message=SimpleNamespace(edit_text=AsyncMock()))
        await admin_del(callback, state)
        self.assertIn(777, config.ADMIN_IDS)
        callback.answer.assert_awaited_with("Asosiy adminni o'chirib bo'lmaydi.", show_alert=True)
        callback.data = "adm:adel:555"
        await admin_del(callback, state)
        self.assertNotIn(555, config.ADMIN_IDS)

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
