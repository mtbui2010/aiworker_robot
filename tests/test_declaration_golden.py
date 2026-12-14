"""The effective declaration of every variant (robot.yaml + variants/<name>.yaml, as robot_body loads it) is unchanged.

The golden files tests/data/declarations/<variant>.json were written BEFORE the layers were rearranged (docs/layers.md);
a value that moves between robot.yaml and a variant file keeps the dump byte-identical, a value that changes does not."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import dump_declarations  # noqa: E402

EXPECTED = ['ffw_bg2', 'ffw_sg2', 'ffw_sg2_pi05', 'ffw_sh5']


@needs_body
class DeclarationGolden(unittest.TestCase):
    def test_the_variants_are_the_four_known_ones(self):
        self.assertEqual(dump_declarations.variants(), EXPECTED)

    def test_every_variant_dump_equals_its_golden_file(self):
        for variant in EXPECTED:
            golden = (dump_declarations.GOLDEN / (variant + '.json')).read_text(encoding='utf-8')
            self.assertEqual(dump_declarations.dump(variant), golden, variant)

    def test_a_changed_value_makes_the_dump_differ(self):
        with tempfile.TemporaryDirectory() as folder:  # a copy of the declaration with one tolerance changed
            shutil.copy(ROOT / 'robot.yaml', folder)
            shutil.copytree(ROOT / 'variants', Path(folder) / 'variants')
            shutil.copytree(ROOT / 'profile', Path(folder) / 'profile')
            copy = Path(folder) / 'robot.yaml'
            copy.write_text(copy.read_text().replace('value: 0.003', 'value: 0.004', 1))
            golden = (dump_declarations.GOLDEN / 'ffw_bg2.json').read_text(encoding='utf-8')
            self.assertNotEqual(dump_declarations.dump('ffw_bg2', root=Path(folder)), golden)


if __name__ == '__main__':
    unittest.main()
