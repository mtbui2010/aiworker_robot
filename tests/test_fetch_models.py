"""sim/scripts/fetch_models.sh: the robot model is the commit of sim/assets.lock, not the newest one.

A local git repository stands for the model repository; nothing is downloaded.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'sim' / 'scripts' / 'fetch_models.sh'
NAME = 'robotis_mujoco_menagerie'
GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@x', GIT_COMMITTER_NAME='t',
               GIT_COMMITTER_EMAIL='t@x', GIT_CONFIG_GLOBAL='/dev/null')


def git(folder, *words):
    done = subprocess.run(['git', '-C', str(folder), *words], env=GIT_ENV, capture_output=True, text=True, check=True)
    return done.stdout.strip()


class LockedCommit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.upstream, self.sim = Path(tmp.name) / 'upstream', Path(tmp.name) / 'sim'
        self.upstream.mkdir()
        git(self.upstream, 'init', '-q', '-b', 'main')
        self.locked, self.newest = self.commit('old'), self.commit('new')
        (self.sim / 'scripts').mkdir(parents=True)
        shutil.copy(SCRIPT, self.sim / 'scripts')
        self.lock(self.locked)
        self.dest = self.sim / 'third_party' / NAME

    def commit(self, text):
        (self.upstream / 'model.xml').write_text(text)
        git(self.upstream, 'add', 'model.xml')
        git(self.upstream, 'commit', '-q', '-m', text)
        return git(self.upstream, 'rev-parse', 'HEAD')

    def lock(self, commit):
        (self.sim / 'assets.lock').write_text('# name  url  commit\n%s  https://example  %s  Apache-2.0\n' % (NAME, commit))

    def fetch(self):
        env = dict(GIT_ENV, MODELS_URL='file://%s' % self.upstream)
        return subprocess.run(['bash', str(self.sim / 'scripts' / 'fetch_models.sh')], env=env,
                              capture_output=True, text=True, timeout=60)

    def test_a_new_download_is_the_locked_commit(self):
        done = self.fetch()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(git(self.dest, 'rev-parse', 'HEAD'), self.locked)
        self.assertEqual((self.dest / 'model.xml').read_text(), 'old')
        self.assertIn('commit: %s' % self.locked, done.stdout)

    def test_a_download_of_another_commit_is_moved_to_the_locked_one(self):
        self.lock(self.newest)
        self.assertEqual(self.fetch().returncode, 0)
        self.lock(self.locked)
        done = self.fetch()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(git(self.dest, 'rev-parse', 'HEAD'), self.locked)

    def test_without_a_locked_commit_nothing_is_downloaded(self):
        (self.sim / 'assets.lock').write_text('# empty\n')
        done = self.fetch()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('assets.lock', done.stderr)
        self.assertFalse(self.dest.exists())


if __name__ == '__main__':
    unittest.main()
