"""The main AI card is `vlm`, a common card of robot_agent; the old name `llm` is its alias and still resolves."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import tempfile
import unittest

from robot_agent.core.ai_cards import boot, declared, migrate

from aiworker_robot.configs import tasks


class VlmCardTest(unittest.TestCase):
    def test_the_main_card_is_vlm_and_llm_is_its_alias(self):
        self.assertNotIn('llm', tasks.AI_CARDS)
        self.assertEqual(declared.declared_cards('aiworker_robot')['vlm']['aliases'], ['llm'])

    def test_the_old_name_llm_resolves_to_the_vlm_card(self):
        with tempfile.TemporaryDirectory() as location:
            items = boot.prepare([], 'aiworker_robot', location)  # a fresh location: declared cards are created
        self.assertIs(migrate.find_item(items, 'llm'), migrate.find_item(items, 'vlm'))
        self.assertEqual(migrate.find_item(items, 'vlm')['type'], 'vlms')
