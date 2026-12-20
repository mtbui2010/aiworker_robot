"""The shipped safety buttons must not be added to buttons.json again when only their group is missing from button_groups.json.
Pure files in a temp folder: no network, no ROS, no robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from aiworker_robot import site


class NoRepeatedButtons(unittest.TestCase):
    def _run_folder(self):
        tmp = Path(tempfile.mkdtemp())
        site.seed_real_buttons(tmp, scene_tasks=False)  # the real robot's set, as `make run` writes it
        return tmp / 'configs' / 'common'

    def _ids(self, common):
        return [b['id'] for b in json.loads((common / 'buttons.json').read_text())]

    def test_group_lost_but_buttons_kept_does_not_repeat_the_buttons(self):
        common = self._run_folder()
        before = self._ids(common)
        groups = json.loads((common / 'button_groups.json').read_text())
        (common / 'button_groups.json').write_text(json.dumps([g for g in groups if g['id'] != 'safety']))  # the group is lost
        for _ in range(3):  # every later run of the site writer
            site.add_missing_real_groups(common)
        after = self._ids(common)
        self.assertEqual({i for i, n in Counter(after).items() if n > 1}, set())
        self.assertEqual(sorted(after), sorted(before))
        self.assertIn('safety', {g['id'] for g in json.loads((common / 'button_groups.json').read_text())})  # the group is back

    def test_group_and_buttons_both_lost_are_added_once(self):
        common = self._run_folder()
        groups = json.loads((common / 'button_groups.json').read_text())
        buttons = json.loads((common / 'buttons.json').read_text())
        (common / 'button_groups.json').write_text(json.dumps([g for g in groups if g['id'] != 'safety']))
        (common / 'buttons.json').write_text(json.dumps([b for b in buttons if b['group'] != 'safety']))
        site.add_missing_real_groups(common)
        site.add_missing_real_groups(common)
        ids = self._ids(common)
        self.assertEqual(ids.count('safety_stop'), 1)
        self.assertEqual(len(ids), len(buttons))


if __name__ == '__main__':
    unittest.main()
