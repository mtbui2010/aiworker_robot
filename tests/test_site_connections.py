"""connections.json across API starts: the site refreshes its own camera entries and keeps all others."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import tempfile
import unittest
from pathlib import Path

from aiworker_robot import site

# what the owner adds in the dashboard (the last one in the older form, without an agent name)
OWNED_BY_USER = [
    {'type': 'visionserve', 'name': 'visionserve', 'config': {'agent_name': 'visionserve', 'url': 'http://vision:1'}},
    {'type': 'vlms', 'name': 'vlm', 'config': {'agent_name': 'vlm', 'servers': []}},
    {'type': 'voices', 'name': 'voice', 'config': {'servers': []}},
]


class SiteConnectionsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        self.path = self.run_dir / 'configs' / 'locations' / site.SITE / 'connections.json'

    def start(self, port=22021, kind='http'):
        site.write_site(self.run_dir, port, kind=kind)
        return json.loads(self.path.read_text())

    def test_the_users_connections_survive_a_restart_and_ours_are_refreshed(self):
        first = self.start(kind='ros_topic')
        self.path.write_text(json.dumps(first + OWNED_BY_USER))
        again = self.start(port=9222, kind='http')
        self.assertEqual(again[len(site.CAMERAS):], OWNED_BY_USER)  # untouched
        ours = again[:len(site.CAMERAS)]
        self.assertEqual([entry['name'] for entry in ours], list(site.CAMERAS))
        self.assertEqual({entry['type'] for entry in ours}, {'http'})  # no ROS entry is left
        self.assertIn(':9222/', ours[0]['config']['url'])
        self.assertEqual(self.start(port=9222), again)  # nothing piles up

    def test_the_ai_cards_and_their_dismissals_survive_a_restart(self):
        card = {'type': 'visions', 'name': 'detector',  # as robot_agent saves a card: no agent name
                'config': {'servers': [{'url': 'http://vision:1', 'model': 'grounded-sam'}]}}
        legacy = [{'type': 'llm', 'name': 'llm_old', 'config': {'url': 'http://llm:1', 'model': 'm'}},
                  {'type': 'stt', 'name': 'stt', 'config': {'url': 'http://stt:1'}}]
        first = self.start()
        self.path.write_text(json.dumps(first + [card] + legacy))
        dismissed = self.path.with_name('ai_cards.json')
        dismissed.write_text('{"migrated": true, "dismissed": ["stt"]}')
        self.assertEqual(self.start()[len(first):], [card] + legacy)  # the site converts nothing
        self.assertEqual(dismissed.read_text(), '{"migrated": true, "dismissed": ["stt"]}')

    def test_a_camera_entry_saved_without_an_agent_name_is_still_ours(self):
        old = [{'type': 'http', 'name': 'head_cam', 'config': {'url': 'http://old/camera/head_cam'}}]
        self.start()
        self.path.write_text(json.dumps(old + OWNED_BY_USER))
        names = [entry['name'] for entry in self.start()]
        self.assertEqual(names, list(site.CAMERAS) + [entry['name'] for entry in OWNED_BY_USER])

    def test_a_damaged_file_stops_the_start_and_is_left_as_it_is(self):
        self.start()
        for damaged in (b'', b'[{"type": "vlms",', b'{"type": "vlms"}', b'["vlm"]', b'\xff\xfe\x00'):
            self.path.write_bytes(damaged)
            with self.assertRaisesRegex(ValueError, 'connections.json', msg=damaged):
                self.start()
            self.assertEqual(self.path.read_bytes(), damaged)


if __name__ == '__main__':
    unittest.main()
