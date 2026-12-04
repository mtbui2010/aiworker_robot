"""Vision find in real MuJoCo: the real RGB-D shot, a FAKE detector whose boxes come from a segmentation render.

The centre must be within 2 cm of GET /scene (which only this test reads), at several places, and find then pick
must lift the object. Needs mujoco, the robot model and robot_body (MUJOCO_GL=egl); skips elsewhere.
AIWORKER_PRINT_ERRORS=1 prints the measured errors.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import io
import math
import os
import sys
import time
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from fake_detector import FakeDetector, seen  # noqa: E402
from test_rgbd_sim import READY, get, make_driver, serve  # noqa: E402  (also sets up the paths)

from aiworker_robot.configs import sage_namemap  # noqa: E402
from aiworker_robot.skills.find import find  # noqa: E402
from aiworker_robot.skills.pick import pick  # noqa: E402

if READY:
    import mujoco
    import numpy

LIMIT_M = 0.02  # the owner's pass mark (robot_agent docs/MAP.md, decision 17)
BODIES = {name: 'pick_' + name for name in ('cube', 'cylinder', 'block')}
# (x, y) of each item on the workbench; the first is where the scene spawns them. All inside what the head camera sees:
# at the start head pose the picture ends about 0.65 m ahead, so an item nearer than about 0.67 m is cut off.
LAYOUTS = (
    {'cube': (0.68, 0.22), 'cylinder': (0.75, 0.08), 'block': (0.82, 0.30)},
    {'cube': (0.70, 0.35), 'cylinder': (0.72, -0.10), 'block': (0.80, 0.15)},
    {'cube': (0.72, -0.20), 'cylinder': (0.90, 0.25), 'block': (0.75, 0.05)},
    {'cube': (0.92, 0.00), 'cylinder': (0.70, 0.20), 'block': (0.78, -0.25)},
    {'cube': (0.80, 0.00), 'cylinder': (0.85, -0.30), 'block': (0.70, -0.35)},
)


def put(driver, body, x, y):
    """Set an item upright at (x, y) on the bench, at its spawn height, at rest."""
    joint = int(driver.model.body_jntadr[driver.model.body(body).id])
    at, speed = int(driver.model.jnt_qposadr[joint]), int(driver.model.jnt_dofadr[joint])
    with driver._lock:
        z = float(driver.model.qpos0[at + 2])
        driver.data.qpos[at:at + 7] = [x, y, z, 1.0, 0.0, 0.0, 0.0]
        driver.data.qvel[speed:speed + 6] = 0.0
        mujoco.mj_forward(driver.model, driver.data)


def segmentation_detector(driver, camera='head_cam'):
    """A detector that is right by construction: the box of the object's pixels in a segmentation render."""
    bodies = {thing['words']: thing['body'] for thing in sage_namemap.OBJECTS.values()}

    def answer(words, picture):
        if mujoco.mj_name2id(driver.model, mujoco.mjtObj.mjOBJ_BODY, bodies[words]) < 0:
            return []  # find asks for every known name; this one is not in the scene
        renderer = mujoco.Renderer(driver.model, height=480, width=640)
        try:
            renderer.enable_segmentation_rendering()
            with driver._lock:
                renderer.update_scene(driver.data, camera=camera)
            segments = renderer.render()  # (object id, object type) per pixel
        finally:
            renderer.close()
        geom = int(driver.model.body_geomadr[driver.model.body(bodies[words]).id])
        mask = numpy.pad((segments[:, :, 0] == geom) & (segments[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)), 1)
        # the render has a few lone pixels far from the object: keep those with all four neighbours, then add the rim
        inner = mask.copy()
        for axis in (0, 1):
            for shift in (1, -1):
                inner &= numpy.roll(mask, shift, axis)
        rows, columns = numpy.nonzero(inner[1:-1, 1:-1])
        if not len(rows):
            return []
        box = [columns.min() - 1.5, rows.min() - 1.5, columns.max() + 1.5, rows.max() + 1.5]
        return [seen(words, [float(v) for v in box], 0.9)]

    return answer


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class VisionFindPosition(unittest.TestCase):
    def setUp(self):
        self.driver = make_driver(motion=False)
        self.addCleanup(self.driver.close)
        self.url = serve(self, self.driver)
        FakeDetector(segmentation_detector(self.driver)).install(self)

    def test_the_centre_is_within_two_centimetres_of_the_scene_at_several_places(self):
        errors = {name: [] for name in BODIES}
        for number, layout in enumerate(LAYOUTS):
            for name, (x, y) in layout.items():
                put(self.driver, BODIES[name], x, y)
            self.driver.step(0.5)  # settle
            out = find(inputs=','.join(BODIES), look_down=False)  # no motion here: look from the start head pose
            self.assertTrue(out['isdone'], 'layout %d: %s' % (number, out))
            truth = get(self.url + '/scene')[1]['items']
            for name, body in BODIES.items():
                entry = out['ins'][name]
                self.assertEqual((entry['source'], entry['body']), ('vision', body))
                off = [a - b for a, b in zip(entry['loc_3d'], truth[body]['pos'])]
                errors[name].append((math.hypot(*off), off))
        if os.environ.get('AIWORKER_PRINT_ERRORS'):
            for name, found in errors.items():
                for error, off in found:
                    print('%-9s %5.1f mm  (dx %+5.1f, dy %+5.1f, dz %+5.1f)'
                          % ((name, error * 1000) + tuple(v * 1000 for v in off)), file=sys.stderr)
        for name, found in errors.items():
            self.assertLess(max(error for error, _ in found), LIMIT_M, name)


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class VisionFindThenPick(unittest.TestCase):
    """The whole way: find (vision) inside pick, then the real motion in physics. About a minute each."""

    def pick_up(self, name, x=None, y=None):
        import motion_provider

        from test_rgbd_sim import declaration

        from aiworker_robot.service import AiworkerAPI, AiworkerService, SceneWorld
        driver = make_driver(motion=True, realtime=True)
        self.addCleanup(driver.close)
        api = AiworkerAPI(declaration(), driver)
        door = AiworkerService(api, SceneWorld(driver, 'workbench_pick_place', 'ffw_bg2'),
                               motion_provider.MotionProvider(api))
        door.start()
        self.addCleanup(door.close)
        patched = mock.patch.dict(os.environ, AIWORKER_SCENE_URL='http://127.0.0.1:%d' % door.port)
        patched.start()
        self.addCleanup(patched.stop)
        FakeDetector(segmentation_detector(driver)).install(self)
        if x is not None:
            put(driver, BODIES[name], x, y)
        time.sleep(1.0)  # the physics runs in real time here: let the items and the head come to rest
        start = float(driver.data.body(BODIES[name]).xpos[2])
        out = pick(inputs=name)
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['object'], BODIES[name])
        time.sleep(4.0)  # still up a few seconds later: the block used to rotate out of the fingers after the lift
        self.assertGreater(float(driver.data.body(BODIES[name]).xpos[2]), start + 0.05, out)  # it went up with the hand

    def test_find_then_pick_lifts_the_cube(self):
        self.pick_up('cube')

    def test_find_then_pick_lifts_the_cylinder(self):
        self.pick_up('cylinder')

    def test_find_then_pick_lifts_the_heavy_tall_block(self):
        self.pick_up('block')  # the 0.6 kg one: gripped high and squeezed again while the fingers still move


if __name__ == '__main__':
    unittest.main()
