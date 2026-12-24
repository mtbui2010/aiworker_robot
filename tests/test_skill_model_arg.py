"""The skills that ask an AI card take `model` (robot_agent docs/ai_cards.md "Named models")."""
import inspect
import unittest
from unittest import mock

from aiworker_robot.skills import vla_bin
from aiworker_robot.skills.find import find
from aiworker_robot.skills.pick import pick, place

try:
    from robot_agent.core.ai_cards import card_model  # noqa: F401
except ImportError:
    card_model = None


class Client:
    def __init__(self, url, broken):
        self.url, self.broken, self.loaded = url, broken, False

    def load(self):
        if self.url in self.broken:
            raise ConnectionError('down')
        self.loaded = True

    def spec(self):
        return {'spec': {'action_dim': len(vla_bin.NAMES), 'state_dim': len(vla_bin.NAMES)}}


@unittest.skipIf(card_model is None, 'needs robot_agent with named models')
class ModelArgument(unittest.TestCase):
    def test_every_skill_that_asks_a_card_takes_model(self):
        for fn in (find, pick, place, vla_bin.vla_bin):
            self.assertEqual(inspect.signature(fn).parameters['model'].default, 'default', fn)

    def test_a_named_vla_model_loads_on_the_next_line_and_keeps_it(self):
        lines = [{'url': 'http://a', 'model': 'act'}, {'url': 'http://b', 'model': 'act'}]
        with mock.patch.object(vla_bin, 'runs_a_robot', return_value=True), \
                mock.patch.object(vla_bin, 'chosen_model', return_value='act'), \
                mock.patch.object(vla_bin, 'card_lines', return_value=lines), \
                mock.patch.object(vla_bin, 'make_client', lambda address=None: Client(address[0], {'http://a'})):
            client, model = vla_bin.load_policy()
        self.assertEqual((client.url, client.loaded, model), ('http://b', True, 'act'))

    def test_no_line_loads_the_model(self):
        lines = [{'url': 'http://a', 'model': 'act'}, {'url': 'http://b', 'model': 'act'}]
        with mock.patch.object(vla_bin, 'runs_a_robot', return_value=True), \
                mock.patch.object(vla_bin, 'chosen_model', return_value='act'), \
                mock.patch.object(vla_bin, 'card_lines', return_value=lines), \
                mock.patch.object(vla_bin, 'make_client', lambda address=None: Client(address[0], {'http://a', 'http://b'})):
            with self.assertRaisesRegex(ConnectionError, 'http://a.*http://b'):
                vla_bin.load_policy()


if __name__ == '__main__':
    unittest.main()
