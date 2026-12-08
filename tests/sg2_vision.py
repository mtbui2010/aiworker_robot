"""Helpers of the SG2 scene-task tests: a detector that is right by construction, and a way to put an item on the bench.

The detector stands in for the `detector` AI card (grounded-sam, a shared server these tests never touch): its boxes come from a
segmentation render of the same MuJoCo world the camera shot comes from, so what is measured is find's own work (look down, RGB-D
shot through the service, box + depth -> a point in the base frame), not a model's mistakes. Needs mujoco (the sim python).
"""
import os

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported

import copy  # noqa: E402

import mujoco  # noqa: E402
import numpy  # noqa: E402

from fake_detector import seen  # noqa: E402

from aiworker_robot.configs import sage_namemap  # noqa: E402

BODIES = {'cube': 'pick_cube', 'cylinder': 'pick_cylinder', 'block': 'pick_block'}  # the scene's three items


def put(world, body, x, y):
    """Set an item upright at (x, y) on the bench, at its spawn height, at rest (a test's placement, not a robot motion)."""
    model = world.model
    joint = int(model.body_jntadr[model.body(body).id])
    at, speed = int(model.jnt_qposadr[joint]), int(model.jnt_dofadr[joint])
    with world.lock:
        world.data.qpos[at:at + 7] = [x, y, float(model.qpos0[at + 2]), 1.0, 0.0, 0.0, 0.0]
        world.data.qvel[speed:speed + 6] = 0.0
        mujoco.mj_forward(model, world.data)


def position(world, body):
    """[x, y, z] of an item's origin now (the ground truth, which only a test reads)."""
    return [float(v) for v in world.items()[body]['pos']]


def segmentation_detector(world, camera='head_cam'):
    """The `answer(words, image)` of a FakeDetector: the box of the pixels of the named item in a segmentation render."""
    bodies = {thing['words']: thing['body'] for thing in sage_namemap.OBJECTS.values()}

    def answer(words, picture):
        body = bodies.get(words)
        if body is None or mujoco.mj_name2id(world.model, mujoco.mjtObj.mjOBJ_BODY, body) < 0:
            return []  # find asks for every known name; this one is not in the scene
        with world.lock:
            data = copy.copy(world.data)  # one instant, rendered outside the physics lock
        renderer = mujoco.Renderer(world.model, height=480, width=640)
        try:
            renderer.enable_segmentation_rendering()
            renderer.update_scene(data, camera=camera)
            segments = renderer.render()  # (object id, object type) per pixel
        finally:
            renderer.close()
        geom = int(world.model.body_geomadr[world.model.body(body).id])
        mask = numpy.pad((segments[:, :, 0] == geom) & (segments[:, :, 1] == int(mujoco.mjtObj.mjOBJ_GEOM)), 1)
        inner = mask.copy()  # drop the lone pixels far from the item: keep those with all four neighbours
        for axis in (0, 1):
            for shift in (1, -1):
                inner &= numpy.roll(mask, shift, axis)
        rows, columns = numpy.nonzero(inner[1:-1, 1:-1])
        if not len(rows):
            return []  # not in this picture
        box = [columns.min() - 1.5, rows.min() - 1.5, columns.max() + 1.5, rows.max() + 1.5]
        return [seen(words, [float(v) for v in box], 0.9)]

    return answer
