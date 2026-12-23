"""The package's tracked configs/ is the site folder of the real robot and every sim (robot_body rule R17).

Every start here runs in a COPY of the package in a temp folder: nothing is written into the repository."""
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / 'aiworker_robot' / 'configs'
SITES = {'sg2_yujin': {'AIWORKER_REAL_ROBOT': '1'}, 'sg2_sim': {'ROBOT': 'ffw_sg2'}, 'aiworker_sim': {'ROBOT': 'ffw_bg2'}}
# prints the files a dry start of the copied package changes (content only) for the environment given
DRY = '''
import json, sys
from pathlib import Path
from aiworker_robot import site
configs = Path(site.__file__).parent / 'configs'
read = lambda: {str(p.relative_to(configs)): p.read_bytes() for p in configs.rglob('*') if p.is_file() and p.suffix != '.pyc'}
before = read()
assert site.write_site(site.PACKAGE_DIR) == configs
after = read()
print(json.dumps(sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))))
'''


def tracked(path):
    return subprocess.run(['git', 'ls-files', str(path)], cwd=ROOT, capture_output=True, text=True).stdout.split()


class TrackedFiles(unittest.TestCase):
    def test_one_button_file_and_one_group_file(self):
        for name in ('buttons.json', 'button_groups.json'):
            self.assertTrue((CONFIGS / 'common' / name).is_file(), name)
            self.assertFalse((CONFIGS / name).exists(), name)

    def test_every_site_has_its_files(self):
        for site_name in SITES:
            folder = CONFIGS / 'locations' / site_name
            for name in ('connections.json', 'skill_configs_override.json', 'ai_cards.json', 'map/topdown.png'):
                self.assertTrue((folder / name).is_file(), '%s/%s' % (site_name, name))

    def test_no_connection_carries_a_secret(self):
        for path in CONFIGS.glob('locations/*/connections.json'):
            for entry in json.loads(path.read_text()):
                for line in [entry['config'], *entry['config'].get('servers', [])]:
                    for key in ('api_key', 'token', 'password', 'headers', 'key'):
                        self.assertFalse(line.get(key), '%s %s %s' % (path, entry['name'], key))

    def test_runtime_state_and_secrets_are_ignored(self):
        names = ['common/world_state.pc.json', 'common/run_records/pc/a.jsonl', 'common/hosts/pc.json',
                 'common/active_location.pc', 'common/buttons.json.bak', 'common/.buttons.json.lock',
                 'common/skill_configs.json.shipped', 'common/logs/x.log', 'locations/sg2_yujin/.env']
        paths = ['aiworker_robot/configs/' + name for name in names] + ['aiworker_robot/data/logs/pc/a.log']
        ignored = subprocess.run(['git', 'check-ignore', *paths], cwd=ROOT, capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(ignored), sorted(paths))


@unittest.skipUnless(importlib.util.find_spec('robot_body'), 'needs robot_body')
class DryStart(unittest.TestCase):
    def test_a_start_of_each_site_changes_no_tracked_file(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(ROOT / 'aiworker_robot', Path(folder) / 'aiworker_robot',
                            ignore=shutil.ignore_patterns('__pycache__', 'data'))
            for name in ('robot.yaml', 'variants', 'profile'):
                source = ROOT / name
                (shutil.copytree if source.is_dir() else shutil.copy)(source, Path(folder) / name)
            paths = [folder] + [p for p in os.environ.get('PYTHONPATH', '').split(os.pathsep) if p and Path(p).resolve() != ROOT]
            for site_name, extra in SITES.items():
                env = {k: v for k, v in os.environ.items() if k not in ('ROBOT', 'AIWORKER_REAL_ROBOT', 'AIWORKER_SHADOW_CAMERAS_URL')}
                env.update(extra, PYTHONPATH=os.pathsep.join(paths), PYTHONDONTWRITEBYTECODE='1')
                done = subprocess.run([os.sys.executable, '-c', DRY], cwd=folder, env=env, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(json.loads(done.stdout.splitlines()[-1]), [], site_name)


class RunScripts(unittest.TestCase):
    def test_the_scripts_keep_no_site_folder_of_their_own_unless_asked(self):
        for name in ('run_real.sh', 'run_scene.sh'):
            text = (ROOT / 'sim' / 'scripts' / name).read_text()
            self.assertIn('AIWORKER_RUN_DIR', text, name)
            self.assertIn('"${SITE_ARGS[@]}"', text, name)


if __name__ == '__main__':
    unittest.main()
