"""ShadowHooks of the SG2 sim: the common shadow behaviour of robot_body over a MujocoWorld.

A second `python -m aiworker_robot.real --link mujoco` with ROBOT_BODY_SHADOW=1 is then a shadow of
another SG2 (the real robot, or a stand-in sim): robot_body's follower reads that one's GET /state
and POSTs it to this one's /shadow/state; the guard (self-collision) and, with ROBOT_BODY_RECON=1,
the surroundings check (robot spheres against a posted cloud) run on a COPY of the sim data.
Not supported (said by describe() / None): a map (the SG2 sim has none: map_contains is None).
The base pose of /state is null on the SG2; a given base pose moves the mocap base body.
"""
import copy
import math

from robot_body.shadow.guard import SelfCollision
from robot_body.shadow.recon import Recon
from robot_body.shadow.routes import attach_hooks

import mujoco

from .service import RealService

SHADOW_ENV = 'ROBOT_BODY_SHADOW'
RECON_ENV = 'ROBOT_BODY_RECON'
BASE_BODY = 'base_link'  # the body that carries the robot (a mocap body in the scene)


class Sg2ShadowHooks:
    """`link`: has `world` (model, data, lock); may have `profile` (grippers), `hold(positions)`."""

    def __init__(self, link, recon=False):
        self.link, self.world = link, link.world
        self.grippers = getattr(getattr(link, 'profile', None), 'grippers', None) or {}
        model = self.world.model
        base = int(model.body(BASE_BODY).id) if _has_body(model, BASE_BODY) else 0
        with self.world.lock:
            home = copy.copy(self.world.data)  # what touches at home is the robot's normal shape
        self.guard = SelfCollision(model, base, home)
        names = lambda body: mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, body)  # noqa: E731
        self.recon = Recon(model, base, None, 'warn', names=names) if recon and base else None

    def describe(self):
        return {'self_collision': bool(self.guard.root), 'surroundings': self.recon is not None,
                'follow': True}

    def _positions(self, state):
        """{joint: value} of a state: its joints, and the fingers from the gripper widths."""
        found = dict((state or {}).get('joints') or {})
        for arm, width in ((state or {}).get('widths') or {}).items():
            if arm in self.grippers:
                found[self.grippers[arm].joint] = self.grippers[arm].angle_of(width)
        return found

    def _write(self, data, positions):
        """Put the joint values into `data` (a joint the model lacks is skipped)."""
        model = self.world.model
        for name, value in positions.items():
            if _has_joint(model, name):
                joint = model.joint(name)
                data.qpos[int(joint.qposadr[0])] = value
                data.qvel[int(joint.dofadr[0])] = 0.0  # the pose is taken, not reached

    def set_state(self, state):
        positions, base = self._positions(state), state.get('base')
        with self.world.lock:
            self._write(self.world.data, positions)
            if base:  # a base pose moves the mocap body (the SG2's /state gives none)
                self._move_base(base)
            mujoco.mj_forward(self.world.model, self.world.data)
            if hasattr(self.link, 'hold'):
                self.link.hold(positions)  # the servos hold the new pose, they do not pull back
        return True

    def _move_base(self, base):
        model, data = self.world.model, self.world.data
        mocap = int(model.body_mocapid[model.body(BASE_BODY).id])
        if mocap >= 0:
            data.mocap_pos[mocap][:2] = [base['x'], base['y']]
            data.mocap_quat[mocap] = [math.cos(base['yaw'] / 2), 0, 0, math.sin(base['yaw'] / 2)]

    def _scratch(self, state):
        """A COPY of the sim data at `state` (None: as the sim is now); the sim does not move."""
        with self.world.lock:
            scratch = copy.copy(self.world.data)
        self._write(scratch, self._positions(state))
        mujoco.mj_forward(self.world.model, scratch)
        return scratch

    def self_collisions(self, state=None):
        return self.guard.pairs(self._scratch(state))

    def map_contains(self, pose):
        return None  # the SG2 sim has no map of its own

    def surroundings_clearance(self, state=None, points=None):
        if self.recon is None:
            return None
        scratch = self._scratch(state)
        if points is not None:
            self.recon.set_cloud(points, scratch)
        return self.recon.hits(scratch)

    def set_cloud(self, points):
        return self.recon.set_cloud(points, self._scratch(None))

    def recon_status(self):
        return self.recon.status() if self.recon else {'enabled': False}


def _has_body(model, name):
    return mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, name) >= 0


def _has_joint(model, name):
    return mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name) >= 0


def shadow_service_class(link, environ, service_class=RealService):
    """`service_class` plus shadow routes when ROBOT_BODY_SHADOW=1 on a sim link; else as is."""
    if environ.get(SHADOW_ENV) != '1' or link.sim_world() is None:
        return service_class
    return attach_hooks(service_class, Sg2ShadowHooks(link, environ.get(RECON_ENV) == '1'))
