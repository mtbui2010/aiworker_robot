"""Every skill call and stop hook still does what it did before the shared client (tests/skill_golden.py).

Allowed without an entry in skill_golden_changes.json: only the ADDED keys `ok` and `code` (hooks: also `isdone`),
with `ok` equal to `isdone` and `code` equal to what robot_agent read before ("unknown" may become "software").
"""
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
        before, after = old['answer'], new['answer']
        self.assertEqual({key: after.get(key) for key in before}, before)
        added = set(after) - set(before)
        self.assertLessEqual(added, ADDED_KEYS)
        done = before.get('isdone', before.get('ok'))
        for key in added & {'ok', 'isdone'}:
            self.assertIs(after[key], done)
        if 'code' in added:
            read_before = old.get('agent_code')
            if done:
                self.assertEqual(after['code'], '')
            elif read_before == 'unknown':
                self.assertIn(after['code'], ('unknown', 'software'))
            else:
                self.assertEqual(after['code'], read_before)


@unittest.skipUnless(READY, 'needs robot_agent (python of env sym)')
class OneResultShape(unittest.TestCase):
    """The goal of the adoption: remove `expectedFailure` when the shared result shape is in."""

    @unittest.expectedFailure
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
