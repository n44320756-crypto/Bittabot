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
