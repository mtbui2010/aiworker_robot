"""The scene manifest another engine builds its stage from: derived from the compiled model, stale means rebuilt."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class StubDriver:
    """What refresh() asks a driver: the scene, its sources and the compiled manifest."""

    scene_file = Path('/x/workbench.xml')

    def __init__(self):
        self.sources = {'workbench.xml': 'aaa', 'assets.lock': 'bbb'}
        self.compiled = 0

    def manifest_sources(self):
        return dict(self.sources)

    def manifest(self):
        from robot_body.unified.mujoco.sources import scene_hash
        self.compiled += 1
        return {'bodies': [], 'sources': dict(self.sources), 'hash': scene_hash(self.scene_file, self.sources)}


@needs_body
class Refresh(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / 'manifest'
        self.driver = StubDriver()

    def refresh(self):
        from aiworker_robot.scene_manifest import refresh
        return refresh(self.driver, self.folder)

    def test_built_once_then_up_to_date_and_rebuilt_when_a_source_changes(self):
        path, said = self.refresh()
        self.assertEqual((path, self.driver.compiled), (self.folder / 'workbench.json', 1))
        self.assertIn('built', said)
        self.assertIn('up to date', self.refresh()[1])
        self.assertEqual(self.driver.compiled, 1)
        self.driver.sources['assets.lock'] = 'ccc'  # another model commit
        said = self.refresh()[1]
        self.assertIn('rebuilt', said)
        self.assertIn('assets.lock', said)
        self.assertEqual(json.loads(path.read_text())['sources']['assets.lock'], 'ccc')

    def test_a_broken_stored_file_is_rebuilt(self):
        path = self.refresh()[0]
        path.write_text('{not json')
        self.assertIn('rebuilt', self.refresh()[1])
        self.assertIn('hash', json.loads(path.read_text()))

    def test_a_folder_that_cannot_be_written_is_a_warning_naming_it(self):
        self.folder.write_text('a file where the folder should be')
        path, said = self.refresh()
        self.assertTrue(said.startswith('WARNING'), said)
        self.assertIn(str(path), said)


@needs_body
class RealScene(unittest.TestCase):
    def test_the_manifest_of_a_real_scene_hashes_the_scene_the_loader_and_the_assets_lock(self):
        try:
            import mujoco  # noqa: F401
        except ImportError:
            self.skipTest('mujoco is not installed')
        if not (ROOT / 'sim' / 'third_party').exists():
            self.skipTest('the robot model is not downloaded')
        from robot_body.unified.declaration import load_declaration

        from aiworker_robot.mujoco_driver import AiworkerMujocoDriver
        from aiworker_robot.scene_manifest import refresh
        declaration = load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', 'mujoco')
        driver = AiworkerMujocoDriver(declaration, scene='workbench_pick_place', realtime=False)
        self.addCleanup(driver.close)
        with tempfile.TemporaryDirectory() as folder:
            data = json.loads(refresh(driver, Path(folder))[0].read_text())
            self.assertIn('up to date', refresh(driver, Path(folder))[1])
        for name in ('workbench_pick_place.xml', 'scripts/scene_loader.py', 'assets.lock'):
            self.assertIn(name, data['sources'])
        self.assertTrue(any(view['name'] == 'head_cam' for view in data['cameras']))
        self.assertGreater(len(data['geoms']), 10)


if __name__ == '__main__':
    unittest.main()
