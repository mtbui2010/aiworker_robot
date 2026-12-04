"""Which files a scene is made of: MuJoCo's own reading (an include is pasted in; the LAST compiler wins).

Needs only robot_body (for DriverError and the hash); the real-scene case also needs sim/third_party.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def write(folder, name, text):
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@needs_body
class SceneFiles(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        top = self.folder.name
        write(top, 'robot/robot.xml', '<mujoco><compiler meshdir="assets"/>'
                                      '<asset><mesh file="arm/link.stl"/></asset></mujoco>')
        write(top, 'robot/assets/arm/link.stl', 'mesh')
        # as in sim/scenes: the include first, the scene's own compiler after it
        self.scene = write(top, 'scenes/scene.xml', '<mujoco><include file="../robot/robot.xml"/>'
                                                    '<compiler meshdir="../robot/assets"/></mujoco>')

    def sources(self):
        from aiworker_robot.scene_files import scene_sources
        return scene_sources(self.scene)

    def test_the_compiler_written_after_the_include_wins(self):
        self.assertEqual(sorted(self.sources()), ['../robot/assets/arm/link.stl', '../robot/robot.xml', 'scene.xml'])

    def test_a_changed_asset_changes_its_hash(self):
        before = self.sources()
        write(self.folder.name, 'robot/assets/arm/link.stl', 'another mesh')
        changed = {name for name, digest in self.sources().items() if before[name] != digest}
        self.assertEqual(changed, {'../robot/assets/arm/link.stl'})

    def test_a_missing_asset_is_named(self):
        from robot_body.unified.driver import DriverError
        (Path(self.folder.name) / 'robot' / 'assets' / 'arm' / 'link.stl').rename(Path(self.folder.name) / 'gone')
        with self.assertRaises(DriverError) as raised:
            self.sources()
        self.assertIn('missing asset', str(raised.exception))
        self.assertIn('link.stl', str(raised.exception))

    def test_a_missing_include_is_named(self):
        from robot_body.unified.driver import DriverError
        write(self.folder.name, 'scenes/scene.xml', '<mujoco><include file="nowhere.xml"/></mujoco>')
        with self.assertRaises(DriverError) as raised:
            self.sources()
        self.assertIn('nowhere.xml', str(raised.exception))


if __name__ == '__main__':
    unittest.main()
