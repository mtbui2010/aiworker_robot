"""The SG2 workshop scene: the swerve base welded, the cameras the model lacks, the BG2 scene's table and items, the ready pose.

Needs mujoco and the downloaded robot model (sim/scripts/fetch_models.sh); skips without them, like tests/test_scenes.py.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'sim' / 'scripts'
sys.path.insert(0, str(SCRIPTS))  # scene_loader lives next to the scene scripts
os.environ.setdefault('MUJOCO_GL', 'egl')  # headless render; set before mujoco is imported

try:
    import mujoco
    import numpy
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

SCENE = 'sg2/workbench_pick_place'  # sim/scenes/sg2/workbench_pick_place.xml
BG2_SCENE = 'workbench_pick_place'
TABLE_AND_ITEMS = ('workbench', 'pick_cube', 'pick_cylinder', 'pick_block')


def ready_pose():
    """poses.ready of the SG2 profile file, as it is (all zero today)."""
    return yaml.safe_load((ROOT / 'profile' / 'ffw_sg2.yaml').read_text())['poses']['ready']


@unittest.skipUnless(READY, 'needs mujoco and sim/scripts/fetch_models.sh to have run')
class Sg2Scene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model, cls.data = scene_loader.load_scene(SCENE, pose=ready_pose(), gravity_compensation=True)

    def test_the_scene_is_in_its_own_folder_so_the_bg2_scene_list_stays_the_three(self):
        self.assertTrue((ROOT / 'sim' / 'scenes' / (SCENE + '.xml')).is_file())
        self.assertEqual(scene_loader.list_scenes(), ['bin_sorting', 'shelf_to_cart_box', 'workbench_pick_place'])

    def test_the_robot_touches_neither_the_bench_nor_an_item_at_the_ready_pose(self):
        model, data = scene_loader.load_scene(SCENE, pose=ready_pose(), gravity_compensation=True)
        scene_loader.step(model, data, 1500)  # 3 s of physics
        robot = {'base_link', 'lift_link', 'arm_base_link'} | {model.body(i).name for i in range(model.nbody)
                                                              if model.body(i).name.startswith(('head_', 'arm_', 'gripper_'))}
        scene = {'workbench', 'pick_cube', 'pick_cylinder', 'pick_block'}
        touching = {(model.body(model.geom_bodyid[c.geom1]).name, model.body(model.geom_bodyid[c.geom2]).name)
                    for c in data.contact[:data.ncon]}
        self.assertEqual([pair for pair in touching if (set(pair) & robot) and (set(pair) & scene)], [])

    def test_the_swerve_base_is_welded_to_the_world(self):
        names = [self.model.joint(i).name for i in range(self.model.njnt)]
        self.assertNotIn('floating_base', names)
        free = [self.model.body(self.model.jnt_bodyid[i]).name for i in range(self.model.njnt)
                if self.model.jnt_type[i] == mujoco.mjtJoint.mjJNT_FREE]
        self.assertEqual(sorted(free), ['pick_block', 'pick_cube', 'pick_cylinder'])  # only the items float
        base = self.model.body('base_link')
        self.assertEqual(int(base.parentid[0]), 0)  # a child of the world, with no joint of its own
        self.assertEqual(int(base.jntnum[0]), 0)

    def test_the_base_stands_where_a_free_base_rests_on_the_floor(self):
        self.assertAlmostEqual(float(self.model.body('base_link').pos[2]), scene_loader.BASE_WELD_Z)
        self.assertAlmostEqual(scene_loader.BASE_WELD_Z, 0.0033, places=4)

    def test_the_cameras_are_the_three_robot_ones_and_the_overview(self):
        self.assertEqual(set(scene_loader.camera_names(self.model)), {'head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview'})
        for name, parent in (('head_cam', 'head_link2'), ('wrist_l_cam', 'arm_l_link7'), ('wrist_r_cam', 'arm_r_link7')):
            self.assertEqual(self.model.body(self.model.cam_bodyid[self.model.camera(name).id]).name, parent)

    def test_every_camera_renders_something(self):
        scene_loader.step(self.model, self.data, 200)
        for name in scene_loader.camera_names(self.model):
            with self.subTest(camera=name):
                picture = scene_loader.render(self.model, self.data, name, 320, 240)
                self.assertGreater(float(numpy.std(picture)), 3.0)  # not one flat colour

    def test_the_table_and_the_items_are_those_of_the_bg2_scene(self):
        bg2, _ = scene_loader.load_scene(BG2_SCENE)
        for name in TABLE_AND_ITEMS:
            with self.subTest(body=name):
                ours, theirs = self.model.body(name), bg2.body(name)
                self.assertTrue(numpy.allclose(ours.pos, theirs.pos), name)
                self.assertAlmostEqual(float(ours.subtreemass[0]), float(theirs.subtreemass[0]))
                geoms = lambda model, body: sorted((tuple(model.geom_size[g]), model.geom_type[g])  # noqa: E731
                                                   for g in range(model.ngeom) if model.geom_bodyid[g] == body.id)
                self.assertEqual(geoms(self.model, ours), geoms(bg2, theirs))
        self.assertEqual(scene_loader.graspable_bodies(self.model), scene_loader.graspable_bodies(bg2))

    def test_the_block_is_still_the_bg2s_0_6_kg_at_x_0_82(self):
        """Job BLK: the mass was NOT lightened (0.2, 0.1, 0.08, 0.05 and 0.02 kg did not make the old grasp hold; the pad centre in
        the profile did, docs/pick_place.md "The SG2") and the spawn was not moved (the new pad centre reaches it)."""
        block = self.model.body('pick_block')
        self.assertTrue(numpy.allclose(block.pos, [0.82, 0.30, 0.77]), block.pos)
        self.assertAlmostEqual(float(block.subtreemass[0]), 0.6)

    def test_the_robot_starts_in_the_profile_ready_pose(self):
        for joint, value in ready_pose().items():
            self.assertAlmostEqual(float(self.data.qpos[self.model.joint(joint).qposadr[0]]), value, delta=1e-9, msg=joint)

    def test_the_scene_runs_without_blowing_up_and_the_items_stay_on_the_bench(self):
        scene_loader.step(self.model, self.data, 500)
        self.assertLess(float(numpy.abs(self.data.qpos).max()), 10)
        for item in scene_loader.graspable_bodies(self.model):
            self.assertGreater(self.data.body(item).xpos[2], 0.7, item)

    def test_the_bg2_scene_is_not_changed_by_the_welding(self):
        bg2, _ = scene_loader.load_scene(BG2_SCENE)
        self.assertEqual(sorted(scene_loader.camera_names(bg2)), ['head_cam', 'overview', 'wrist_l_cam', 'wrist_r_cam'])
        self.assertNotIn('base_link', [bg2.body(i).name for i in range(bg2.nbody)])  # the BG2 model has no such body

    def test_models_yaml_says_the_sg2_is_available_with_a_fixed_base(self):
        models = yaml.safe_load((ROOT / 'sim' / 'models.yaml').read_text())['models']
        self.assertEqual(models['ffw_sg2']['status'], 'available')
        self.assertEqual(models['ffw_sg2']['base'], 'fixed')
        self.assertEqual(models['ffw_sg2']['cameras'], 'none_in_model')
        self.assertEqual(models['ffw_bg2']['status'], 'available')
        self.assertEqual(models['ffw_sh5']['status'], 'skeleton')


if __name__ == '__main__':
    unittest.main()
