"""A restarted scene server is still emergency-stopped until a clear (robot_body's saved latch)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)

import contextlib
import importlib.util
import io
import os
import signal
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'sim' / 'scripts'
sys.path.insert(0, str(ROOT))


def import_server():
    """sim/scripts/scene_server.py as a fresh module."""
    spec = importlib.util.spec_from_file_location('scene_server_latch_test', SCRIPTS / 'scene_server.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Door:
    """Stands in for the built service: a real API over robot_body's fake driver, no scene and no port."""

    def __init__(self):
        from robot_body.unified.api import RobotAPI
        from robot_body.unified.declaration import load_declaration
        from robot_body.unified.fake import FakeDriver
        declaration = load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', 'mujoco')
        self.api, self.world, self.port = RobotAPI(declaration, FakeDriver(declaration)), mock.Mock(), 0

    def close(self):
        pass


@needs_body
class SavedLatch(unittest.TestCase):
    def serve(self, press):
        """One life of the server's main(): (latched when it served, the result of a press)."""
        server, seen = import_server(), []

        def while_serving(door, stop):
            seen.append(door.api.health()['estopped'])
            if press:
                seen.append(door.api.estop().ok)

        with mock.patch.object(server, 'build_door', Door), mock.patch.object(server, 'serve', while_serving), \
                mock.patch.dict(sys.modules, camera_publisher=mock.Mock()), mock.patch.object(signal, 'signal'), \
                contextlib.redirect_stdout(io.StringIO()):
            server.main()
        return seen

    def test_a_press_is_still_latched_after_a_restart(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, ROBOT_LATCH_DIR=folder), \
                mock.patch.object(sys, 'path', list(sys.path)):
            self.assertEqual(self.serve(press=True), [False, True])
            self.assertEqual(self.serve(press=False), [True])
            self.assertEqual(len(list(Path(folder).iterdir())), 1)

    def test_the_suite_never_keeps_a_latch_in_the_checkout(self):
        folder = Path(os.environ['ROBOT_LATCH_DIR']).resolve()  # set by tests/offline_guard.py
        self.assertNotIn(ROOT, [folder, *folder.parents])


if __name__ == '__main__':
    unittest.main()
