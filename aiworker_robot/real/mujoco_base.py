"""KinematicBase: the SG2's mobile base in MuJoCo as a body that the link MOVES, with odometry and a fake lidar.

No wheel physics (the wheels are visual): the scene loader makes `base_link` a mocap body, and each control tick of the link
integrates the velocity command into a new pose for it. The pose is only taken when the robot, at that pose, touches nothing
new of the scene (a wall, a table, an item): then the base stops dead (its command is dropped) and says what it hit, so
it stops at a wall and cannot tunnel through one (a tick is a few millimetres at the service's speed cap).
The lidar is the robot's merged `/scan` (dual_laser_merger): rays cast with `mujoco.mj_multiRay` from the two lidars, the hit
points put in base_link and binned by bearing from the base origin, the nearest per bin, a FIXED 960 rays. Not modelled
(assumed): the real lidars' blind sector, noise, motion blur.

Every method that touches `data` is called with the world's lock held (MujocoLink does), never from two threads at once.
"""
import math

import mujoco
import numpy as np

from .base import (SCAN_ANGLE_MIN, SCAN_COUNT, SCAN_INCREMENT, SCAN_RANGE_MAX, SCAN_RANGE_MIN, BaseScan, BaseState,
                   wrap)
from .link import LinkError

BASE_BODY = 'base_link'  # the body that carries the robot (scene_loader makes it a mocap body)
OVERSAMPLE = 4  # native rays per output ray and per lidar: the binning from two lidar origins leaves no holes
SCENE_GROUPS = np.array([1, 1, 0, 0, 1, 1], dtype=np.uint8)  # geom groups the lidar sees; 2 and 3 are the robot's own (visual, collision)
SELF_RECASTS = 4  # a ray that hits a part of the robot in a scene group is cast again from behind it this many times at most


def yaw_quaternion(yaw):
    """The (w, x, y, z) quaternion of a rotation about z."""
    return np.array([math.cos(yaw / 2.0), 0.0, 0.0, math.sin(yaw / 2.0)])


def body_mount(model, data, body_name, base_name=BASE_BODY):
    """{x, y, z, yaw_rad} of a body in the base's frame (z in the world) from the model, or None when the model has no such body."""
    try:
        body, base = data.body(body_name), data.body(base_name)
    except KeyError:
        return None
    relative = base.xmat.reshape(3, 3).T @ (body.xpos - base.xpos)  # the lidar's position in the base frame
    turned = base.xmat.reshape(3, 3).T @ body.xmat.reshape(3, 3)  # its orientation in the base frame
    return {'x': float(relative[0]), 'y': float(relative[1]), 'z': float(body.xpos[2]), 'yaw_rad': math.atan2(turned[1, 0], turned[0, 0])}


class KinematicBase:
    """`lidars` = {'left': {frame, x, y, z, yaw_rad}, ...} from the profile (the URDF), used for a lidar the MJCF has no body for."""

    def __init__(self, model, data, lidars, tick_s, odom_noise=0.0, seed=None, odom_bias=(0.0, 0.0)):
        self.model, self.data, self.tick_s = model, data, tick_s
        self.odom_bias = tuple(odom_bias)  # (linear, angular): a SYSTEMATIC odometry error, a fraction of every step (job SL1)
        self.body = model.body(BASE_BODY)
        self.mocap = int(model.body_mocapid[self.body.id])
        if self.mocap < 0:
            raise LinkError('the scene has no kinematic base: %s is not a mocap body (scene_loader makes it one)' % BASE_BODY)
        self.z = float(data.mocap_pos[self.mocap][2])
        self.truth = [float(data.mocap_pos[self.mocap][0]), float(data.mocap_pos[self.mocap][1]), 0.0]  # x, y, yaw in the world
        self.odom = [0.0, 0.0, 0.0]  # the odometry frame starts where the base stood
        self.odom_noise, self.random = odom_noise, np.random.default_rng(seed)
        self.velocity, self.expires, self.blocked = (0.0, 0.0, 0.0), 0.0, ''
        self.robot_geoms = model.body_rootid[model.geom_bodyid] == self.body.id  # every geom of the robot, by its tree
        self.mounts, self.lidar_source = self._find_mounts(lidars)

    # ----- the lidars -----
    def _find_mounts(self, lidars):
        """([(x, y, z, yaw)] in the base frame, how they were found): from the model's own bodies, else from the profile."""
        mounts, found, missing = [], [], []
        for side in sorted(lidars):
            spec = lidars[side]
            mount = body_mount(self.model, self.data, spec['frame'])
            if mount is None:  # the MJCF has no lidar body: the URDF's mount of the profile stands in
                missing.append(spec['frame'])
                mount = {'x': spec['x'], 'y': spec['y'], 'z': self.z + spec['z'], 'yaw_rad': spec['yaw_rad']}
            else:
                found.append(spec['frame'])
            mounts.append((mount['x'], mount['y'], mount['z'], mount['yaw_rad']))
        if missing:
            return mounts, 'the model has no body %s: mounts from the profile (the URDF)' % ', '.join(missing)
        return mounts, 'mounts of the model bodies %s' % ', '.join(found)

    def scan(self, stamp):
        """The merged BaseScan of the world as it is now."""
        x, y, yaw = self.truth
        ranges = np.full(SCAN_COUNT, SCAN_RANGE_MAX)
        native = np.arange(OVERSAMPLE * SCAN_COUNT) * (SCAN_INCREMENT / OVERSAMPLE) + SCAN_ANGLE_MIN
        for mount_x, mount_y, mount_z, mount_yaw in self.mounts:
            base_angles = native + mount_yaw  # the ray directions in the base frame
            world_angles = base_angles + yaw
            origin = np.array([x + mount_x * math.cos(yaw) - mount_y * math.sin(yaw),
                               y + mount_x * math.sin(yaw) + mount_y * math.cos(yaw), mount_z])
            distance = self._cast(origin, world_angles)
            hit = distance >= 0.0
            px = mount_x + distance[hit] * np.cos(base_angles[hit])  # the hit points in the base frame
            py = mount_y + distance[hit] * np.sin(base_angles[hit])
            reach, bearing = np.hypot(px, py), np.arctan2(py, px)
            index = np.rint((bearing - SCAN_ANGLE_MIN) / SCAN_INCREMENT).astype(int) % SCAN_COUNT
            seen = (reach >= SCAN_RANGE_MIN) & (reach < SCAN_RANGE_MAX)
            np.minimum.at(ranges, index[seen], reach[seen])  # the nearest return of every bearing
        return BaseScan(tuple(float(r) for r in ranges), stamp)

    def _cast(self, origin, angles):
        """Distance (m) along each horizontal ray from `origin`; -1 where nothing of the scene was hit."""
        count = len(angles)
        vectors = np.stack([np.cos(angles), np.sin(angles), np.zeros(count)], axis=1)
        geom, distance = np.full(count, -1, dtype=np.int32), np.full(count, -1.0)
        mujoco.mj_multiRay(self.model, self.data, origin, vectors.ravel(), SCENE_GROUPS, 1, self.body.id, geom, distance,
                           None, count, SCAN_RANGE_MAX)
        for ray in np.nonzero((geom >= 0) & self.robot_geoms[np.maximum(geom, 0)])[0]:  # a part of the robot in a scene group
            distance[ray] = self._cast_past_robot(origin, vectors[ray], float(distance[ray]))
        return distance

    def _cast_past_robot(self, origin, vector, travelled):
        """The distance of the first scene geom behind the robot's own parts along one ray, -1 when none."""
        geom, ray = np.zeros(1, dtype=np.int32), np.zeros(1)
        for _ in range(SELF_RECASTS):
            start = origin + vector * (travelled + 1e-4)
            mujoco.mj_multiRay(self.model, self.data, start, vector, SCENE_GROUPS, 1, self.body.id, geom, ray, None, 1,
                               SCAN_RANGE_MAX)
            if geom[0] < 0:
                return -1.0
            travelled += float(ray[0]) + 1e-4
            if not self.robot_geoms[geom[0]]:
                return travelled
        return -1.0

    # ----- the motion -----
    def command(self, vx, vy, wz, expires_at):
        """Drive with this velocity (base frame) until `expires_at` on the link's clock."""
        self.velocity, self.expires = (vx, vy, wz), expires_at

    def stop(self):
        self.velocity = (0.0, 0.0, 0.0)

    def tick(self, now):
        """Move the base by one tick of its command if the robot touches nothing new there; drop the command when it does."""
        if now >= self.expires:
            self.velocity = (0.0, 0.0, 0.0)  # the command's duration is over: the base stops by itself
        vx, vy, wz = self.velocity
        if vx == 0.0 and vy == 0.0 and wz == 0.0:
            return
        dt, (x, y, yaw) = self.tick_s, self.truth
        candidate = [x + (vx * math.cos(yaw) - vy * math.sin(yaw)) * dt, y + (vx * math.sin(yaw) + vy * math.cos(yaw)) * dt,
                     wrap(yaw + wz * dt)]
        hit = self._touches_new(candidate)
        if hit:
            self.blocked, self.velocity = 'stopped by %s' % hit, (0.0, 0.0, 0.0)
            return
        self.blocked = ''
        self._place(candidate)
        self._integrate_odometry(vx * dt, vy * dt, wz * dt)

    def _place(self, pose):
        """Put the mocap body at `pose` (x, y, yaw in the world) and remember it."""
        self.truth = pose
        self.data.mocap_pos[self.mocap] = [pose[0], pose[1], self.z]
        self.data.mocap_quat[self.mocap] = yaw_quaternion(pose[2])

    def _touches_new(self, candidate):
        """The name of the scene geom the robot would touch at `candidate` and does not touch now, else ''."""
        before = self._robot_scene_pairs()
        old = list(self.truth)
        self._place(candidate)
        mujoco.mj_kinematics(self.model, self.data)
        mujoco.mj_collision(self.model, self.data)
        pairs = self._robot_scene_pairs()
        new = sorted(pairs - before)
        if new:
            self._place(old)  # the next step puts the geoms back where they were
            return self._name_of(new[0][1])
        return ''

    def _robot_scene_pairs(self):
        """{(robot geom, other geom)} of the contacts between a part of the robot and anything that is not the robot."""
        pairs = set()
        for contact in self.data.contact[:self.data.ncon]:
            first, second = int(contact.geom1), int(contact.geom2)
            if self.robot_geoms[first] != self.robot_geoms[second]:
                pairs.add((first, second) if self.robot_geoms[first] else (second, first))
        return pairs

    def _name_of(self, geom):
        """A geom's name, else its body's (the scenes name what they build)."""
        return self.model.geom(geom).name or self.model.body(self.model.geom_bodyid[geom]).name or 'geom %d' % geom

    def _integrate_odometry(self, dx, dy, dyaw):
        """Add the applied motion (base frame) to the odometry, each part off by `odom_noise` (a fraction, gaussian) when set,
        and every step scaled by `odom_bias` (a drift that does not average out, like a wheel radius that is a few percent off)."""
        linear_bias, angular_bias = self.odom_bias
        dx, dy, dyaw = dx * (1.0 + linear_bias), dy * (1.0 + linear_bias), dyaw * (1.0 + angular_bias)
        if self.odom_noise:
            dx, dy, dyaw = (value * (1.0 + self.odom_noise * self.random.standard_normal()) for value in (dx, dy, dyaw))
        x, y, yaw = self.odom
        self.odom = [x + dx * math.cos(yaw) - dy * math.sin(yaw), y + dx * math.sin(yaw) + dy * math.cos(yaw), wrap(yaw + dyaw)]

    def state(self, stamp, truth=False):
        """The BaseState: the odometry pose (or the true one) and the velocity applied now."""
        x, y, yaw = self.truth if truth else self.odom
        return BaseState(x, y, yaw, *self.velocity, stamp, self.blocked)
