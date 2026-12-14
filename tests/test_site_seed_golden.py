"""What a first start writes for the BG2 sim, the SG2 sim and the real SG2 (buttons, groups, layers, connections) and the manifest
each reads is unchanged by the layering of the shipped config files (docs/layers.md). The golden file was written before it."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import dump_site_seed  # noqa: E402


@needs_body
class SiteSeedGolden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.golden = json.loads(dump_site_seed.GOLDEN.read_text(encoding='utf-8'))
        cls.now = json.loads(dump_site_seed.text())  # through JSON, like the golden file

    def test_the_three_cases_are_there(self):
        self.assertEqual(sorted(self.golden), ['bg2_sim', 'real_sg2', 'sg2_sim'])

    def test_each_case_writes_the_same_files_with_the_same_content(self):
        for name in self.golden:
            self.assertEqual(sorted(self.now[name]['files']), sorted(self.golden[name]['files']), name)
            for path, content in self.golden[name]['files'].items():
                self.assertEqual(self.now[name]['files'][path], content, (name, path))

    def test_each_case_reads_the_same_manifest(self):
        for name in self.golden:
            self.assertEqual(self.now[name]['manifest'], self.golden[name]['manifest'], name)

    def test_the_golden_holds_the_buttons_of_each_site(self):  # guards the guard: the three sets really differ
        sets = {name: [b['id'] for b in self.golden[name]['files']['common/buttons.json']] for name in self.golden}
        self.assertIn('safety_arm', sets['real_sg2'])
        self.assertNotIn('find_cube', sets['real_sg2'])
        self.assertIn('find_cube', sets['sg2_sim'])
        self.assertNotIn('safety_arm', sets['bg2_sim'])


if __name__ == '__main__':
    unittest.main()
