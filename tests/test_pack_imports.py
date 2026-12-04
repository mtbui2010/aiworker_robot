"""robot_agent imports the robot pack's adapter first: each of these must import in a fresh interpreter.

Found live: an import cycle left the pack without an adapter, so /robot/manifest answered 503 and the
emergency stop never reached the robot service.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

MODULES = ('aiworker_robot.configs.adapter', 'aiworker_robot.skills._motion_client', 'aiworker_robot.skills._common',
           'aiworker_robot.skills._robot_data')


@needs_body
class FreshImports(unittest.TestCase):
    def test_every_entry_module_imports_on_its_own(self):
        for module in MODULES:
            with self.subTest(module=module):
                done = subprocess.run([sys.executable, '-B', '-c', 'import %s' % module], capture_output=True,
                                      text=True, timeout=120)
                self.assertEqual(done.returncode, 0, done.stderr[-600:])


if __name__ == '__main__':
    unittest.main()
