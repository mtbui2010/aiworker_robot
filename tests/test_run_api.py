"""Who the API listens to: `make api-set HOST=` is remembered (robot_agent's file), API_HOST= is for one run; the
remembered host opens the API only. A stub stands for robot_agent's tool."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402
import test_run_motion  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUTSIDE = ('MAKEFLAGS', 'MAKELEVEL', 'SIM', 'MOTION', 'API_HOST', 'API_SAVED_HOST', 'ROBOT_RUN_SPEC', 'ROBOT_API_FILE')


@needs_body
class MakeApiHostTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.parent = Path(folder.name)

    def tool(self, saved):
        api = self.parent / 'robot_agent' / 'robot_agent' / 'api'
        api.mkdir(parents=True)
        (api / 'trusted_dashboards.py').write_text('print(%r)\n' % saved)

    def start_line(self, *words):
        env = {k: v for k, v in os.environ.items() if k not in OUTSIDE}
        out = subprocess.run(['make', '-n', 'run', 'SIM=mujoco', 'DOCKER=echo', 'AIWORKER_PARENT=%s' % self.parent, *words],
                             cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60).stdout
        return next(line for line in out.splitlines() if line.endswith('run_scene.sh start'))

    def test_the_remembered_host_reaches_the_container_as_the_api_only_host(self):
        self.tool('0.0.0.0')
        self.assertIn('-e API_SAVED_HOST=0.0.0.0', self.start_line())
        given = self.start_line('API_HOST=127.0.0.1')                 # this run only
        self.assertIn('-e API_HOST=127.0.0.1', given)
        self.assertNotIn('API_SAVED_HOST', given)

    def test_nothing_is_passed_for_this_machine_only_or_an_old_agent(self):
        self.assertNotIn('HOST=', self.start_line())                  # no tool in the parent folder
        self.tool('127.0.0.1')
        self.assertNotIn('HOST=', self.start_line())

    def test_the_api_targets_use_the_file_of_the_mounted_agent_and_may_save_a_host(self):
        self.tool('unused')
        env = {k: v for k, v in os.environ.items() if k not in OUTSIDE}
        out = subprocess.run(['make', '-n', 'api-list', 'AIWORKER_PARENT=%s' % self.parent], cwd=str(ROOT), env=env,
                             capture_output=True, text=True, timeout=60).stdout
        self.assertIn('%s/robot_agent/api.local' % self.parent, out)
        self.assertNotIn('--no-saved-host', out)


class RunSceneSavedHostTest(unittest.TestCase):
    start = test_run_motion.RunSceneMotionTest.start

    def test_the_remembered_host_opens_the_api_and_never_the_scene_server(self):
        for motion in ('0', '1'):
            scene, api = self.start({'MOTION': motion, 'API_SAVED_HOST': '0.0.0.0'})
            self.assertEqual(scene, [motion, '127.0.0.1'])
            self.assertIn('--host 0.0.0.0', api)

    def test_a_host_given_for_the_run_wins(self):
        _, api = self.start({'API_HOST': '127.0.0.1', 'API_SAVED_HOST': '0.0.0.0'})
        self.assertIn('--host 127.0.0.1', api)


if __name__ == '__main__':
    unittest.main()
