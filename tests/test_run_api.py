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
OUTSIDE = ('MAKEFLAGS', 'MAKELEVEL', 'SIM', 'MOTION', 'API_HOST', 'API_SAVED_HOST', 'ROBOT_RUN_SPEC', 'ROBOT_API_FILE',
           'ROBOT_AGENT_DIR', 'API_AGENT_DIR')


def clean_env(**extra):
    """The environment without anything that points at a robot_agent: the default (the mounted one) is tested."""
    env = {k: v for k, v in os.environ.items() if k not in OUTSIDE}
    paths = env.get('PYTHONPATH', '').split(os.pathsep)
    env['PYTHONPATH'] = os.pathsep.join(p for p in paths if p and not (Path(p) / 'robot_agent').is_dir())
    env.update(extra)
    return env


def agent_at(folder, saved):
    """A stub robot_agent checkout: an importable package with a tool that prints `saved`."""
    api = folder / 'robot_agent' / 'api'
    api.mkdir(parents=True)
    (folder / 'robot_agent' / '__init__.py').write_text('')
    (api / 'trusted_dashboards.py').write_text('print(%r)\n' % saved)
    return folder


@needs_body
class MakeApiHostTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.parent = Path(folder.name)

    def tool(self, saved):
        agent_at(self.parent / 'robot_agent', saved)

    def dry(self, *words, env=None):
        """make -n; without `env` no import finds a robot_agent (one may be installed on this machine)."""
        hidden = () if env else ('FIND_AGENT=pass',)
        done = subprocess.run(['make', '-n', *words, *hidden, 'AIWORKER_PARENT=%s' % self.parent], cwd=str(ROOT),
                              env=env or clean_env(), capture_output=True, text=True, timeout=60)
        return done.stdout + done.stderr

    def start_line(self, *words, env=None):
        out = self.dry('run', 'SIM=mujoco', 'DOCKER=echo', *words, env=env)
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
        out = self.dry('api-list')
        self.assertIn('%s/robot_agent/api.local' % self.parent, out)
        self.assertNotIn('--no-saved-host', out)
        self.assertNotIn('ROBOT_API_FILE', self.start_line())         # the container finds that file by itself

    def test_the_agent_checkout_follows_the_rule_of_robot_body(self):
        self.tool('unused')                                           # the sibling: used last
        found = agent_at(self.parent / 'robot_agent_found', 'unused')
        named = agent_at(self.parent / 'robot_agent_named', 'unused')
        imported = clean_env()
        imported['PYTHONPATH'] = os.pathsep.join(filter(None, (str(found), imported['PYTHONPATH'])))
        self.assertIn('%s/api.local' % found, self.dry('api-list', env=imported))
        for words, env in (((), dict(imported, ROBOT_AGENT_DIR=str(named))),
                           (('ROBOT_AGENT_DIR=%s' % named,), imported),
                           (('API_AGENT_DIR=%s' % named,), imported)):
            self.assertIn('%s/api.local' % named, self.dry('api-list', *words, env=env))

    def test_the_container_reads_the_file_that_the_api_targets_edit(self):
        self.tool('0.0.0.0')
        agent_at(self.parent / 'robot_agent_wt', '0.0.0.0')
        line = self.start_line('ROBOT_AGENT_DIR=%s/robot_agent_wt' % self.parent)
        self.assertIn('-e ROBOT_API_FILE=/aiworker_parent/robot_agent_wt/api.local', line)
        self.assertIn('-e API_SAVED_HOST=0.0.0.0', line)

    def test_a_remembered_host_opens_nothing_when_the_container_cannot_enforce_it(self):
        # the mounted agent has no list of who may command
        agent_at(self.parent / 'robot_agent_wt', '0.0.0.0')
        line = self.start_line('ROBOT_AGENT_DIR=%s/robot_agent_wt' % self.parent)
        self.assertNotIn('API_SAVED_HOST', line)
        # the file is outside the mounted folder: the container cannot read it
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        self.tool('0.0.0.0')
        agent_at(Path(outside.name) / 'robot_agent', '0.0.0.0')
        words = 'ROBOT_AGENT_DIR=%s/robot_agent' % outside.name
        line = self.start_line(words)
        self.assertNotIn('API_SAVED_HOST', line)
        self.assertNotIn('ROBOT_API_FILE', line)
        self.assertIn('WARNING', self.dry('run', 'SIM=mujoco', 'DOCKER=echo', words))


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
