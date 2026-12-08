"""At the start (ready) pose the robot touches nothing, in every scene of every variant that runs.

Real MuJoCo (python of env kcare_mujoco); skips without mujoco, the robot model or robot_body.
The rule and its tolerance are robot_body.card.clearance: every colliding robot geom keeps 1 mm from
every scene geom, at the start and after 3 s of physics. The fixed base has no support geom to excuse.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import body_folder  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))
os.environ.setdefault('MUJOCO_GL', 'egl')

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available() and body_folder() is not None
except ImportError:  # system python has no mujoco: the tests skip
    READY = False


def running_variants():
    """The declarations of the variants `make run` does not refuse."""
    from robot_body.unified.declaration import load_declaration
    found = [load_declaration(ROOT / 'robot.yaml', path.stem, 'mujoco')
             for path in sorted((ROOT / 'variants').glob('*.yaml'))]
    # D1: the SG2 is supported too now, but its scenes are in sim/scenes/sg2/ (tests/test_sg2_scene.py); these are the BG2's scenes
    return [declaration for declaration in found if declaration.status == 'supported' and declaration.variant != 'ffw_sg2']


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class StartPose(unittest.TestCase):
    def test_no_scene_starts_with_the_robot_touching_it(self):
        from robot_body.card.clearance import scene_files, start_faults
        variants, scenes = running_variants(), scene_files(ROOT / 'sim' / 'scenes')
        self.assertEqual([d.variant for d in variants], ['ffw_bg2'])  # a new one is looked at too
        self.assertEqual(len(scenes), 3)
        for declaration in variants:
            for scene in scenes:
                with self.subTest(variant=declaration.variant, scene=scene.stem):
                    self.assertEqual(start_faults(declaration, scene), [])
