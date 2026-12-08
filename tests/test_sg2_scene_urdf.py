"""The SG2 scene's arms stand where the URDF (the service's kinematic model) says: tool poses of the service are the hand's real place.

The menagerie MJCF mounts the torso 25.4 mm further forward than the URDF's lift joint origin; a grasp planned on the URDF then
missed by 2.5 cm. scene_loader puts the torso where the URDF has it. Needs mujoco and the robot model; skips without them.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))  # scene_loader lives next to the scene scripts
os.environ.setdefault('MUJOCO_GL', 'egl')  # headless render; set before mujoco is imported

try:
    import mujoco
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

from aiworker_robot.urdf_kinematics import UrdfModel  # noqa: E402

SCENE = 'sg2/workbench_pick_place'
URDF = ROOT / 'profile' / 'ffw_sg2' / 'ffw_sg2_follower.urdf'
TOLERANCE_M = 0.002  # the MJCF and the URDF may differ by a rounding of their meshes, not by centimetres


def poses():
    """{pose name: {joint: value}} of the SG2 profile file."""
    return yaml.safe_load((ROOT / 'profile' / 'ffw_sg2.yaml').read_text())['poses']


@unittest.skipUnless(READY, 'needs mujoco and sim/scripts/fetch_models.sh to have run')
class ArmsStandWhereTheUrdfSays(unittest.TestCase):
    def test_every_arm_link_of_every_named_pose_is_within_two_millimetres_of_the_urdf(self):
        urdf = UrdfModel.from_file(URDF)
        for name, pose in poses().items():
            model, data = scene_loader.load_scene(SCENE, pose=pose, gravity_compensation=True)
            root = data.body(scene_loader.BASE_BODY).xpos  # the urdf's root frame: the welded base_link
            for side in ('l', 'r'):
                for link in ('arm_%s_link1' % side, 'arm_%s_link4' % side, 'arm_%s_link7' % side):
                    joints = {joint: float(data.qpos[model.joint(joint).qposadr[0]]) for joint in urdf.movable_joints(link)}
                    expected = urdf.forward(link, joints)[0]
                    reached = [float(v) for v in data.body(link).xpos - root]
                    for axis, (want, got) in enumerate(zip(expected, reached)):
                        self.assertAlmostEqual(got, want, delta=TOLERANCE_M, msg='%s %s axis %d' % (name, link, axis))


if __name__ == '__main__':
    unittest.main()
