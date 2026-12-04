"""Every skill call and stop hook still does what it did before the shared client (tests/skill_golden.py).

Allowed without an entry in skill_golden_changes.json: only the ADDED keys `ok` and `code` (hooks: also `isdone`),
with `ok` equal to `isdone` and `code` equal to what robot_agent read before. The one exception is
UNKNOWN_NOW_SOFTWARE: those cases, each named in the CHANGELOG, read "unknown" before and "software" now.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
import skill_golden as golden  # noqa: E402

try:
    import robot_agent  # noqa: F401
    READY = True
except ImportError:
    READY = False

ADDED_KEYS = {'ok', 'code', 'isdone'}
CHANGELOG = Path(__file__).resolve().parents[1] / 'CHANGELOG.md'
# the AI cards (CHANGELOG "ai-cards"), recorded after the golden file: a camera answer names the card line
# that served, and an answer from the simulator's ground truth says so
CARD_KEY = 'detector'
TRUTH_NOTE = ' (simulator ground truth, not the camera: no detector card)'
# robot_agent checks once and replans after "unknown", but ends the run after "software" (contract/recovery.py)
UNKNOWN_NOW_SOFTWARE = frozenset({
    'arm_joints_bad_arm', 'dlift_no_inputs', 'find_nothing_asked', 'grip_no_inputs', 'init_arm_full_hand',
    'moveh_unknown_name', 'movej_misspelt', 'movej_nothing', 'pick_bad_arm'})


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


@unittest.skipUnless(READY, 'needs robot_agent (python of env sym)')
class SkillGolden(unittest.TestCase):
    maxDiff = None

    def test_every_case_is_recorded(self):
        self.assertEqual(sorted(load(golden.GOLDEN)), sorted(golden.CASES))

    def test_every_accepted_change_names_its_contract_row(self):
        for name, change in load(golden.CHANGES).items():
            self.assertIn(name, golden.CASES)
            self.assertRegex(change.get('why', ''), r'api_contract\.md [A-Z]\d+', name)

    def test_the_changelog_names_every_case_that_now_stops_the_run(self):
        text = CHANGELOG.read_text()
        self.assertEqual([name for name in sorted(UNKNOWN_NOW_SOFTWARE) if '`%s`' % name not in text], [])

    def test_requests_and_answers_are_unchanged(self):
        recorded, changes = load(golden.GOLDEN), load(golden.CHANGES)
        for name in golden.CASES:
            with self.subTest(case=name):
                self.check(name, recorded[name], changes.get(name), golden.run_case(name))

    def check(self, name, old, change, new):
        if change:  # an intended change is compared exactly
            self.assertEqual(new, {'requests': change['requests'], 'answer': change['answer']})
            return
        self.assertEqual(new['requests'], old['requests'])
        before, after = old['answer'], dict(new['answer'])
        if 'msg' in after:  # a hook may answer without one
            after['msg'] = after['msg'].replace(TRUTH_NOTE, '')
        self.assertEqual({key: after.get(key) for key in before}, before)
        added = set(after) - set(before)
        if name.startswith('find_vision'):
            added.discard(CARD_KEY)
        self.assertLessEqual(added, ADDED_KEYS)
        done = before.get('isdone', before.get('ok'))
        for key in added & {'ok', 'isdone'}:
            self.assertIs(after[key], done)
        if 'code' in added:
            read_before = old.get('agent_code')
            if done:
                self.assertEqual(after['code'], '')
            elif name in UNKNOWN_NOW_SOFTWARE:
                self.assertEqual((read_before, after['code']), ('unknown', 'software'))
            else:
                self.assertEqual(after['code'], read_before)


@unittest.skipUnless(READY, 'needs robot_agent (python of env sym)')
class OneResultShape(unittest.TestCase):
    """The goal of the adoption: every answer has the shared shape."""

    def test_every_answer_has_ok_and_code(self):
        for name, case in golden.CASES.items():
            if case[0] == 'adapter.body_capabilities':  # not a result
                continue
            answer = golden.run_case(name)['answer']
            self.assertEqual({'ok', 'code', 'isdone', 'msg'} - set(answer), set(), name)
            self.assertIs(answer['ok'], answer['isdone'], name)
            self.assertEqual(answer['code'] == '', answer['ok'], name)


if __name__ == '__main__':
    unittest.main()
