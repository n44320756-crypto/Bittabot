import random
import unittest

from tests.test_rules import init_data  # noqa: F401  (muhitni sozlaydi)
from bot import webapp


class Fixed(random.Random):
    def __init__(self, seq):
        super().__init__()
        self.seq = list(seq)

    def choice(self, xs):
        return self.seq.pop(0)

    def randint(self, a, b):
        return self.seq.pop(0)


class MiniGames(unittest.TestCase):
    def test_coin(self):
        self.assertEqual(webapp.coin("heads", Fixed(["heads"]))[1], 1.9)
        self.assertEqual(webapp.coin("heads", Fixed(["tails"]))[1], 0)

    def test_dice(self):
        self.assertEqual(webapp.dice("low", Fixed([3]))[1], 1.9)
        self.assertEqual(webapp.dice("high", Fixed([3]))[1], 0)
        self.assertEqual(webapp.dice("5", Fixed([5]))[1], 5)
        self.assertEqual(webapp.dice("5", Fixed([4]))[1], 0)

    def test_slot(self):
        self.assertEqual(webapp.slot(Fixed(["💎"] * 3))[1], 20)
        self.assertEqual(webapp.slot(Fixed(["🍒"] * 3))[1], 10)
        self.assertEqual(webapp.slot(Fixed(["🍒", "🍒", "⭐"]))[1], 1.5)
        self.assertEqual(webapp.slot(Fixed(["🍒", "🍋", "⭐"]))[1], 0)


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
