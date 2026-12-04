"""docs/ROBOT_CARD.md answers every item of robot_body's catalogue (`make check-robot` judges them)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

CARD = Path(__file__).resolve().parents[1] / 'docs' / 'ROBOT_CARD.md'


@needs_body
class RobotCard(unittest.TestCase):
    def test_every_item_is_answered(self):
        from robot_body.card.card import load_card
        from robot_body.card.items import ITEMS
        card = load_card(CARD)
        self.assertEqual((card.problem, card.errors, card.package), ('', {}, 'aiworker_robot'))
        self.assertEqual(set(card.entries), {item.id for item in ITEMS})  # a new item needs an answer
