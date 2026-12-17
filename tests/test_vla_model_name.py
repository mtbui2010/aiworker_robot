"""vla_bin names the served model in its answer and in end.txt, so a run is never mistaken for another model."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_vla_bin import run  # noqa: E402


class ModelName(unittest.TestCase):

    def test_the_answer_names_the_model(self):
        result, _, _ = run(seconds=1, stop=False)
        self.assertIn('model sg2-bin', result['msg'])
        self.assertEqual(result['model'], 'sg2-bin')

    def test_end_txt_names_the_model(self):
        with tempfile.TemporaryDirectory() as folder:
            run(log=folder, seconds=1, stop=False)
            (run_folder,) = Path(folder).iterdir()
            self.assertIn('model sg2-bin', (run_folder / 'end.txt').read_text())


if __name__ == '__main__':
    unittest.main()
