"""Mini app removal must not remove the bot or its saved menu images."""
import unittest
from unittest.mock import AsyncMock
from types import SimpleNamespace
from aiohttp.test_utils import TestClient, TestServer
from tests import test_rules  # noqa: F401 (test environment)
from bot import health, media
from bot.main import reset_chat_menu


class BotOnly(unittest.IsolatedAsyncioTestCase):
    async def test_old_pages_and_api_endpoints_are_unavailable(self):
        async with TestClient(TestServer(health.build())) as client:
            response = await client.get("/healthz")
            self.assertEqual(response.status, 200)
            self.assertEqual((await response.json())["data"]["service"], "bittabot")
            for path in ("/", "/app", "/app/admin", "/app/admin?tab=pay", "/users/5", "/settings", "/api/stats", "/wapi/me", "/assets/index.js", "/app/img/main.jpg"):
                with self.subTest(path=path):
                    self.assertEqual((await client.get(path)).status, 404)
            for path in ("/api/settings", "/wapi/buy", "/wapi/admin/admins"):
                with self.subTest(path=path):
                    self.assertEqual((await client.post(path, json={})).status, 404)

    async def test_startup_resets_saved_telegram_menu_to_commands(self):
        bot = SimpleNamespace(set_chat_menu_button=AsyncMock())
        await reset_chat_menu(bot)
        self.assertEqual(bot.set_chat_menu_button.await_args.kwargs["menu_button"].type, "commands")

    def test_menu_images_are_preserved_outside_web_app(self):
        self.assertTrue((media.IMG / "main.jpg").is_file())
        self.assertEqual(media.IMG.name, "img")
        self.assertEqual(media.IMG.parent.name, "bot")
