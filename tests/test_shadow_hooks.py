"""The SG2 sim as a SHADOW: the common hooks of robot_body over a MujocoWorld (aiworker_robot/real/shadow_hooks.py).

robot_body's contract suite (`check_shadow_hooks`) runs on a tiny two-joint model always, and on the SG2 model of the scene
sg2/workbench_pick_place when the robot model files are there (sim/scripts/fetch_models.sh); else that class skips.
The routes are tested on a service over a FakeLink on an ephemeral loopback port; nothing here starts a robot or a sim.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

import real_fixture

try:
    import mujoco
    from robot_body.shadow.hooks import check_shadow_hooks
    from aiworker_robot.real.shadow_hooks import Sg2ShadowHooks, shadow_service_class
    BODY = True
except ImportError:  # no mujoco or no robot_body here
    BODY = False
try:
    import scene_loader
    MODELS = BODY and scene_loader.models_available()
except ImportError:
    MODELS = False

# two sibling bodies on slides along x: j1 at -0.6 puts the first one into the second
TINY = """<mujoco><worldbody><body name="base_link">
  <body name="a" pos="0.3 0 0"><joint name="j1" type="slide" axis="1 0 0" range="-1 1"/>
    <geom type="sphere" size="0.05"/></body>
  <body name="b" pos="-0.3 0 0"><joint name="j2" type="slide" axis="1 0 0" range="-1 1"/>
    <geom type="sphere" size="0.05"/></body>
</body></worldbody></mujoco>"""
CLEAR = {'joints': {'j1': 0.0, 'j2': 0.0}}
COLLIDING = {'joints': {'j1': -0.6, 'j2': 0.0}}


class Stand:
    """What a MujocoLink gives the hooks: its world, and `hold` (recorded here)."""

    def __init__(self, world, grippers=None):
        self.world, self.held = world, {}
        self.profile = type('Profile', (), {'grippers': grippers or {}})()

    def sim_world(self):
        return self.world

    def hold(self, positions):
        self.held.update(positions)


class TinyWorld:
    def __init__(self, xml=TINY):
        self.model = mujoco.MjModel.from_xml_string(xml)
        self.data = mujoco.MjData(self.model)
        self.lock = threading.RLock()


def read_back(world):
    return {'joints': {name: float(world.data.joint(name).qpos[0]) for name in ('j1', 'j2')}}


@unittest.skipUnless(BODY, 'needs mujoco and robot_body (ROBOT_BODY_DIR)')
class TinyModelContract(unittest.TestCase):
    def setUp(self):
        self.world = TinyWorld()
        self.stand = Stand(self.world)
        self.hooks = Sg2ShadowHooks(self.stand)

    def test_the_contract_suite_finds_no_problem(self):
        problems = check_shadow_hooks(self.hooks, clear=CLEAR, colliding=COLLIDING,
                                      read_back=lambda: read_back(self.world))
        self.assertEqual(problems, [])

    def test_a_check_does_not_move_the_sim(self):
        self.assertEqual(self.hooks.self_collisions(COLLIDING), [('a', 'b')])
        self.assertEqual(read_back(self.world)['joints'], {'j1': 0.0, 'j2': 0.0})

    def test_a_taken_pose_is_held_by_the_servos(self):
        self.hooks.set_state({'joints': {'j1': 0.2, 'nonexistent': 1.0}})
        self.assertEqual(read_back(self.world)['joints']['j1'], 0.2)
        self.assertEqual(self.stand.held['j1'], 0.2)

    def test_no_map_and_no_surroundings_say_so(self):
        self.assertIsNone(self.hooks.map_contains({'x': 0.0, 'y': 0.0}))
        self.assertIsNone(self.hooks.surroundings_clearance(CLEAR))
        self.assertEqual(self.hooks.describe(), {'self_collision': True, 'surroundings': False, 'follow': True})

    def test_a_cloud_point_inside_a_part_is_a_hit_when_recon_is_on(self):
        hooks = Sg2ShadowHooks(self.stand, recon=True)
        self.assertTrue(hooks.describe()['surroundings'])
        hits = hooks.surroundings_clearance(CLEAR, points=[[0.37, 0.0, 0.0]])  # 0.07 m from body a (radius 0.05 + pad 0.03)
        self.assertEqual([hit['body'] for hit in hits], ['a'])
        self.assertEqual(hooks.surroundings_clearance(CLEAR, points=[[0.0, 5.0, 0.0]]), [])


@unittest.skipUnless(MODELS, 'the ROBOTIS model files are missing (sim/scripts/fetch_models.sh): the SG2 model is not tested')
class Sg2ModelContract(unittest.TestCase):
    def test_the_contract_suite_on_the_sg2_scene(self):
        from aiworker_robot.real.mujoco_world import MujocoWorld
        from aiworker_robot.real.profile import load_real_profile
        profile = load_real_profile('ffw_sg2')
        world = MujocoWorld('sg2/workbench_pick_place', profile.poses.get('ready', {}))
        hooks = Sg2ShadowHooks(Stand(world, profile.grippers))
        names = ('arm_l_joint1', 'arm_l_joint4')
        clear = {'joints': {name: 0.0 for name in names}, 'widths': {'left': 0.02}}
        # a pose of the left arm folded back into the torso is the colliding example
        folded = {'joints': {'arm_l_joint1': 0.0, 'arm_l_joint2': 1.5, 'arm_l_joint4': -2.6}}
        seen = lambda: {'joints': {name: float(world.data.joint(name).qpos[0]) for name in names}}  # noqa: E731
        self.assertEqual(check_shadow_hooks(hooks, clear=clear, read_back=seen), [])
        self.assertEqual(hooks.map_contains({'x': 0.0, 'y': 0.0}), None)
        self.assertIsInstance(hooks.self_collisions(folded), list)  # whether it collides is not asserted


@unittest.skipUnless(MODELS, 'the ROBOTIS model files are missing (sim/scripts/fetch_models.sh): the SG2 model is not tested')
class Sg2GoldenCollision(unittest.TestCase):
    """Golden poses found on a live SG2 shadow (scan of /shadow/check, no motion): one joint, inside its range."""

    ALL_ZERO = {'lift_joint': 0.0, 'head_joint1': 0.0, 'head_joint2': 0.0,
                **{'arm_%s_joint%d' % (side, i): 0.0 for side in 'lr' for i in range(1, 8)}}

    @classmethod
    def setUpClass(cls):
        from aiworker_robot.real.mujoco_world import MujocoWorld
        from aiworker_robot.real.profile import load_real_profile
        profile = load_real_profile('ffw_sg2')
        cls.world = MujocoWorld('sg2/workbench_pick_place', profile.poses.get('ready', {}))
        cls.profile = profile

    def hooks(self, recon=False):
        return Sg2ShadowHooks(Stand(self.world, self.profile.grippers), recon=recon)

    def pairs(self, hooks, lift):
        found = hooks.self_collisions({'joints': {**self.ALL_ZERO, 'lift_joint': lift}})
        return sorted(tuple(sorted(pair)) for pair in found)

    def test_lift_down_to_minus_0_25_puts_both_grippers_into_the_base(self):
        # lift range is [-0.5, 0]: -0.25 is inside it; the pair names are those of the live run
        self.assertEqual(self.pairs(self.hooks(), -0.25),
                         [('base_link', 'gripper_l_l2'), ('base_link', 'gripper_r_r2')])

    def test_lift_at_minus_0_20_is_the_clear_neighbour(self):
        self.assertEqual(self.pairs(self.hooks(), -0.20), [])
        self.assertEqual(self.pairs(self.hooks(), 0.0), [])

    def test_surroundings_name_the_link_with_a_negative_clearance(self):
        hooks = self.hooks(recon=True)
        hooks.set_state({'joints': self.ALL_ZERO})  # the pose of the live run: arms hang down
        link = [float(v) for v in self.world.data.body('arm_l_link4').xpos]
        near = [link[0], link[1] + 0.17, link[2]]  # live run: clearance -0.0117 m (outside the 0.01 m self zone)
        hits = hooks.surroundings_clearance({'joints': self.ALL_ZERO}, points=[near])
        self.assertEqual([hit['body'] for hit in hits], ['arm_l_link4'])
        self.assertLess(hits[0]['clearance_m'], 0.0)
        self.assertGreater(hits[0]['clearance_m'], -0.05)

    def test_surroundings_far_and_just_clear_points_are_clear(self):
        hooks = self.hooks(recon=True)
        hooks.set_state({'joints': self.ALL_ZERO})
        link = [float(v) for v in self.world.data.body('arm_l_link4').xpos]
        clear = [link[0], link[1] + 0.25, link[2]]  # live run: no hit at 0.19 m and beyond
        self.assertEqual(hooks.surroundings_clearance({'joints': self.ALL_ZERO}, points=[clear, [5.0, 5.0, 2.0]]), [])


@unittest.skipUnless(BODY, 'needs mujoco and robot_body (ROBOT_BODY_DIR)')
class ShadowRoutes(real_fixture.RealServiceTest):
    """The same service with and without ROBOT_BODY_SHADOW=1, on a FakeLink and the tiny world."""

    def serve(self, environ):
        stand = Stand(TinyWorld())
        service = shadow_service_class(stand, environ)(self.api, '127.0.0.1', 0)
        service.start()
        self.addCleanup(service.close)
        return service, stand

    def call(self, service, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request('http://127.0.0.1:%d%s' % (service.port, path), data, method=method,
                                         headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=5) as reply:
                return reply.status, json.load(reply)
        except urllib.error.HTTPError as err:
            return err.code, None

    def test_without_the_variable_there_are_no_shadow_routes(self):
        service, _ = self.serve({})
        self.assertIs(type(service), real_fixture.RealService)
        self.assertEqual(self.call(service, 'GET', '/shadow/status')[0], 404)
        self.assertEqual(self.call(service, 'POST', '/shadow/state', {})[0], 404)
        self.assertEqual(self.call(service, 'GET', '/state')[0], 200)  # the robot's own routes are as before

    def test_with_the_variable_the_status_says_what_is_supported(self):
        service, _ = self.serve({'ROBOT_BODY_SHADOW': '1'})
        status, body = self.call(service, 'GET', '/shadow/status')
        self.assertEqual(status, 200)
        self.assertEqual(body['supported'], {'self_collision': True, 'surroundings': False, 'follow': True})

    def test_a_posted_state_is_taken_and_a_collision_is_named(self):
        service, stand = self.serve({'ROBOT_BODY_SHADOW': '1'})
        status, body = self.call(service, 'POST', '/shadow/state', {'joints': COLLIDING['joints']})
        self.assertEqual((status, body['collisions']), (200, [['a', 'b']]))
        self.assertEqual(stand.held['j1'], -0.6)
        status, body = self.call(service, 'POST', '/shadow/check', {'candidates': [CLEAR['joints']]})
        self.assertEqual(body['collisions'], [])

    def test_a_sim_less_link_never_gets_the_routes(self):
        link = real_fixture.FakeLink(['j1'])
        self.assertIs(shadow_service_class(link, {'ROBOT_BODY_SHADOW': '1'}), real_fixture.RealService)


if __name__ == '__main__':
    unittest.main()
