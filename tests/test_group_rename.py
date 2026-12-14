"""The SG2 dashboard's `safety` and `base` groups were shipped with long explanations as names. The shipped names are short now; a button file of an
earlier run gets the short name only where the name is still exactly the old shipped text: a name the user edited is never touched."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import tempfile
import unittest
from pathlib import Path

from aiworker_robot import site

OLD_SAFETY = 'Safety: use Physical AI Manager or this UI, one at a time, never both'
OLD_BASE = 'Base: small steps at 0.1 m/s and 0.2 rad/s, Arm first, stops 0.4 m before an obstacle'
NEW_SAFETY = 'Safety · Physical AI Manager or this UI, one at a time'  # still names the other controller: the dashboard shows the group name as the warning
NEW_BASE = 'Base · Arm first'


def names(common):
    return {g['id']: g['name'] for g in json.loads((common / 'button_groups.json').read_text())}


class ShortGroupNames(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name)
        self.common = self.run_dir / 'configs' / 'common'
        site.seed_real_buttons(self.run_dir)  # first start: the shipped files are written whole

    def write_names(self, **by_id):
        groups = json.loads((self.common / 'button_groups.json').read_text())
        for group in groups:
            group['name'] = by_id.get(group['id'], group['name'])
        (self.common / 'button_groups.json').write_text(json.dumps(groups))

    def test_a_first_start_writes_the_short_names(self):
        shown = names(self.common)
        self.assertEqual((shown['safety'], shown['base']), (NEW_SAFETY, NEW_BASE))

    def test_the_old_long_names_of_an_earlier_run_become_the_short_ones(self):
        self.write_names(safety=OLD_SAFETY, base=OLD_BASE)
        site.seed_real_buttons(self.run_dir)
        shown = names(self.common)
        self.assertEqual((shown['safety'], shown['base']), (NEW_SAFETY, NEW_BASE))

    def test_a_name_the_user_edited_is_left_as_it_is(self):
        self.write_names(safety='My safety', base=OLD_BASE + ' (mine)')
        site.seed_real_buttons(self.run_dir)
        shown = names(self.common)
        self.assertEqual((shown['safety'], shown['base']), ('My safety', OLD_BASE + ' (mine)'))

    def test_the_other_groups_and_the_buttons_do_not_change(self):
        before_buttons = (self.common / 'buttons.json').read_text()
        before = names(self.common)
        self.write_names(safety=OLD_SAFETY, base=OLD_BASE)
        site.seed_real_buttons(self.run_dir)
        after = names(self.common)
        self.assertEqual({k: v for k, v in after.items() if k not in ('safety', 'base')}, {k: v for k, v in before.items() if k not in ('safety', 'base')})
        self.assertEqual((self.common / 'buttons.json').read_text(), before_buttons)


if __name__ == '__main__':
    unittest.main()
