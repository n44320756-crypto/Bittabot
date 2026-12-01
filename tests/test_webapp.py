import unittest

from tests.test_rules import init_data  # noqa: F401  (muhitni sozlaydi)
from bot import webapp


class ShopScope(unittest.IsolatedAsyncioTestCase):
    async def test_customer_app_has_no_play_endpoint(self):
        from aiohttp import web
        app = web.Application()
        webapp.mount(app)
        routes = {(r.method, r.resource.canonical) for r in app.router.routes()}
        self.assertNotIn(("POST", "/wapi/play"), routes)
        self.assertIn(("POST", "/wapi/buy"), routes)
        self.assertIn(("GET", "/wapi/games/{code}"), routes)

    async def test_shop_keyboard_does_not_launch_mini_app(self):
        from bot.h_shop import SHOP_KB
        self.assertTrue(SHOP_KB.inline_keyboard)
        for row in SHOP_KB.inline_keyboard:
            for button in row:
                self.assertIsNone(button.web_app)

    async def test_payments_launch_from_admin_menu(self):
        from bot.h_admin import menu_kb
        buttons = [b for row in menu_kb().inline_keyboard for b in row if b.web_app]
        self.assertTrue(any(b.web_app.url.endswith("/app/admin?tab=pay") for b in buttons))


class Delivery(unittest.TestCase):
    def test_giftcard_codes(self):
        from bot import h_shop
        self.assertEqual(h_shop.delivery("giftcard", {"codes": ["AAA-1"]}), {"codes": ["AAA-1"]})
        self.assertIsNone(h_shop.delivery("giftcard", {"codes": []}))
        self.assertIn("<code>AAA-1</code>", h_shop.delivery_text("giftcard", {"codes": ["AAA-1"]}))

    def test_number_refund_only_before_phone_is_issued(self):
        from bot import h_shop
        self.assertTrue(h_shop.should_refund("number", {"refunded": True}))
        self.assertTrue(h_shop.should_refund("number", {}))
        self.assertFalse(h_shop.should_refund("number", {"refunded": False, "phone": "+1"}))
        self.assertFalse(h_shop.should_refund("number", {"phone": "+1"}))
        self.assertTrue(h_shop.should_refund("giftcard", {"refunded": False}))

    def test_delivery_text_escapes_html(self):
        from bot import h_shop
        self.assertNotIn("<b>", h_shop.delivery_text("number", {"phone": "<b>x</b>"}))


class Channels(unittest.TestCase):
    def test_channel_ref(self):
        self.assertEqual(webapp.channel_ref("https://t.me/mychan"), "@mychan")
        self.assertEqual(webapp.channel_ref("@mychan"), "@mychan")
        self.assertEqual(webapp.channel_ref("-1001234"), "-1001234")
        with self.assertRaises(ValueError):
            webapp.channel_ref("https://t.me/+AbCd")

    def test_is_member(self):
        from bot.mw import is_member
        for st in ("creator", "administrator", "member"):
            self.assertTrue(is_member(st))
        self.assertFalse(is_member("left"))
        self.assertFalse(is_member("kicked"))
        self.assertTrue(is_member("restricted", True))
        self.assertFalse(is_member("restricted", False))
