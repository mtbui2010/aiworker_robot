"""The scripted expert: stages of the real task as grasp-point moves of both hands, turned into joint targets by IK.

It is privileged (it knows where the bottle stands, and reads its true pose once before the right hand approaches);
it is a data generator, not a policy. It never reads the judge.
"""
import numpy as np

from handover.ik import ArmIK, gripper_rotation, slerp
from handover.world import BOTTLE

TURNED_AT = 0.75  # the hand has its grasp orientation after this share of the way (assumed)


def smooth(s):
    """Minimum-jerk time law on [0, 1]."""
    s = min(max(s, 0.0), 1.0)
    return s * s * s * (10 - 15 * s + 6 * s * s)


def approach_seconds(approach, rate=15):
    """How long the approach takes: up to the gripper command of a demo that grasped at `grasp_frame`."""
    frame = approach.get("grasp_frame", np.median(approach["grasp_frames"]))
    return float(frame - approach["close_lead_frames"]) / rate


def approach_path(start, via, end, n=400):
    """share of the start-end distance still to go -> point, along the curve that leaves towards `via` and arrives from it."""
    start, via, end = (np.asarray(p, float) for p in (start, via, end))
    u = np.linspace(0.0, 1.0, n)[:, None]
    points = (1 - u) ** 2 * start + 2 * u * (1 - u) * via + u**2 * end
    left = np.minimum.accumulate(np.linalg.norm(points - end, axis=1) / np.linalg.norm(start - end))
    return lambda share: np.array([np.interp(share, left[::-1], points[::-1, k]) for k in range(3)])


class Hand:
    """The commanded state of one arm: joint targets, the grasp pose they give, the gripper target."""

    def __init__(self, ik, start_q, grip):
        self.ik, self.q, self.grip = ik, np.array(start_q, float), grip
        self.pos, self.rot = ik.pose(self.q)
        self.plan = None
        self.max_error = 0.0

    def move(self, pos=None, rot=None, seed=None, grip=None):
        """Aim at a new pose over the coming stage; a part left out stays as it is."""
        self.plan = (self.pos.copy(), self.rot.copy(), self.pos if pos is None else np.asarray(pos, float),
                     self.rot if rot is None else rot, self.q.copy(), self.q.copy() if seed is None else np.array(seed, float),
                     self.grip, self.grip if grip is None else grip)

    def follow(self, path):
        """path(s) -> (position, rotation, joint posture) over the coming stage: a way that is not a straight move."""
        self.plan = ("path", path, self.grip)

    def joints(self, seed):
        """Joint-space move to the joint values `seed` (the way home)."""
        self.plan = ("joints", self.q.copy(), np.array(seed, float), self.grip)

    def tick(self, s):
        if self.plan is None:
            return
        if isinstance(self.plan[0], str) and self.plan[0] == "path":
            _, path, grip = self.plan
            self.pos, self.rot, posture = path(s)
            self.q, error, _ = self.ik.solve(self.pos, self.rot, self.q, posture=posture)
            self.max_error = max(self.max_error, error)
            self.grip = grip
            return
        if isinstance(self.plan[0], str):
            _, q0, q1, grip = self.plan
            self.q = q0 + (q1 - q0) * smooth(s)
            self.pos, self.rot = self.ik.pose(self.q)
            return
        p0, r0, p1, r1, q0, seed, g0, g1 = self.plan
        a = smooth(s)
        self.pos, self.rot = p0 + (p1 - p0) * a, slerp(r0, r1, a)
        self.q, error, _ = self.ik.solve(self.pos, self.rot, self.q, posture=q0 + (seed - q0) * a)
        self.max_error = max(self.max_error, error)
        self.grip = g0 + (g1 - g0) * min(1.0, s * 1.25)  # the gripper finishes before the stage ends


class Expert:
    def __init__(self, config, model, data, bottle_xy, box_pose, table_z):
        task, grip = config["task"], config["gripper"]
        self.task, self.grip_cfg = task, grip
        self.model, self.data = model, data
        self.bottle_xy, self.box_pose, self.table_z = np.array(bottle_xy, float), box_pose, table_z
        self.bottle_cfg, self.box_cfg = config["bottle"], config["box"]
        self.seeds = task["arm_seeds"]
        self.left, self.right = (Hand(ArmIK(model, s, task["grasp_point_link7"], data.qpos), self.seeds[n]["start"],
                                      grip["open_rad"]) for s, n in (("l", "left"), ("r", "right")))
        self.home = {"left": (self.left.pos.copy(), self.left.rot.copy()), "right": (self.right.pos.copy(), self.right.rot.copy())}

    def stages(self):
        """(name, seconds, set-up function), in order; a set-up gives each hand its aim when its stage starts."""
        sec = self.task["seconds"]
        rest = self.rest  # the joints lag the command: wait for them as the teleoperator does
        order = [("reach", self.reach), ("advance", self.advance), ("settle_grasp", rest), ("close", self.close),
                 ("lift", self.lift), ("carry_to_handover", self.carry), ("settle_carry", rest),
                 ("approach_right", self.approach_right), ("settle_right", rest), ("close_right", self.close_right),
                 ("open_left", self.open_left), ("carry_to_box", self.to_box),
                 ("settle_drop", rest), ("open_right", self.open_right), ("retreat_right", self.retreat_right)]
        out = [(name, sec[name], self._fresh(setup)) for name, setup in order]
        if "approach" in self.task:  # one measured approach instead of reach, advance and the wait after them
            out[:3] = [("approach", approach_seconds(self.task["approach"]), self._fresh(self.approach))]
        return out

    def _fresh(self, setup):
        """A stage starts with both hands at rest: only what its set-up aims at moves (an old aim is never replayed)."""
        def start():
            self.left.plan = self.right.plan = None
            setup()
        return start

    def rest(self):
        """No new command."""

    def measured_point(self, hand):
        """Where the grasp point of a hand really is (the command runs ahead of it)."""
        return hand.ik.pose(self.data.qpos[hand.ik.qadr])[0]

    # -- left hand: pick --------------------------------------------------------------------------------------------
    def grasp_pose(self):
        c0, cx, cy = self.task["left_grasp_yaw_fit"]
        yaw = c0 + cx * self.bottle_xy[0] + cy * self.bottle_xy[1]  # the demos turn the hand with the bottle's place
        rot, approach = gripper_rotation(yaw, self.task["left_grasp_pitch"])
        point = np.array([*self.bottle_xy, self.table_z + self.task["left_grasp_height_m"]])
        return point, rot, approach

    def reach(self):
        point, rot, approach = self.grasp_pose()
        self.left.move(point - approach * self.task["pregrasp_back_m"], rot, self.seeds["left"]["grasp"])
        self.right.joints(self.seeds["right"]["wait"])  # the demos bring the free hand forward meanwhile

    def advance(self):
        point, rot, _ = self.grasp_pose()
        self.left.move(point, rot, self.seeds["left"]["grasp"])

    def approach(self):
        """To the bottle in one go, ending from behind it, at the pace of the demos' commands."""
        point, rot, forward = self.grasp_pose()
        start, turned = self.left.pos.copy(), self.left.rot.copy()
        where = approach_path(start, point - forward * self.task["pregrasp_back_m"], point)
        left_q, seed = self.left.q.copy(), np.array(self.seeds["left"]["grasp"], float)
        profile = np.array(self.task["approach"]["profile"], float)  # (time left, distance left), both as shares

        def path(s):
            left = float(np.interp(1.0 - s, profile[:, 0], profile[:, 1]))
            done = 1.0 - left
            return where(left), slerp(turned, rot, min(done / TURNED_AT, 1.0)), left_q + (seed - left_q) * done

        self.left.follow(path)
        self.right.joints(self.seeds["right"]["wait"])

    def close(self):
        self.left.move(grip=self.grip_cfg["close_rad"])

    def handover_rotation(self):
        return gripper_rotation(self.task["left_handover_yaw"], self.task["left_handover_pitch"])

    def lift(self):
        """Up, already turning towards the hand-over."""
        rot, _ = self.handover_rotation()
        self.left.move(self.left.pos + [0, 0, self.task["lift_m"]], slerp(self.left.rot, rot, self.task["lift_turn"]))

    def carry(self):
        rot, _ = self.handover_rotation()
        self.left.move(self.task["handover_point"], rot, self.seeds["left"]["handover"])
        point, rot_r, approach = self.receive_pose(np.array(self.task["handover_point"]), self.task["left_grasp_height_m"])
        self.right.move(point - approach * self.task["pregrasp_back_m"], rot_r, self.seeds["right"]["handover"])

    # -- handover ---------------------------------------------------------------------------------------------------
    def receive_pose(self, axis_point, at_height):
        """Right grasp pose for a bottle whose axis passes through axis_point, `at_height` above its bottom."""
        rot, approach = gripper_rotation(self.task["right_handover_yaw"], self.task["right_handover_pitch"])
        height = self.task["right_grasp_height_m"] - at_height
        return axis_point + [0, 0, height], rot, approach

    def bottle_axis_point(self):
        """The true point of the bottle's axis at the right hand's grasp height, and the bottom's height."""
        body = self.data.body(BOTTLE)
        axis = body.xmat.reshape(3, 3)[:, 2]
        return body.xpos + axis * self.task["right_grasp_height_m"]

    def approach_right(self):
        point = self.bottle_axis_point()
        _, rot, _ = self.receive_pose(point, self.task["right_grasp_height_m"])
        self.right.move(point, rot, self.seeds["right"]["handover"])

    def close_right(self):
        self.right.move(grip=self.grip_cfg["close_rad"])

    def open_left(self):
        self.left.move(grip=self.grip_cfg["open_rad"])

    # -- right hand: into the box -----------------------------------------------------------------------------------
    def to_box(self):
        rot, _ = gripper_rotation(self.task["drop_yaw"], self.task["drop_pitch"], self.task["drop_roll"])  # tipped, as in the demos
        # the bottle hangs where the hand took it: aim the measured offset from the grasp point at the box middle
        offset = self.data.body(BOTTLE).xpos[:2] - self.measured_point(self.right)[:2]
        turned = rot @ self.right.rot.T
        offset = (turned @ np.r_[offset, 0.0])[:2]
        point = np.array([self.box_pose[0] - offset[0], self.box_pose[1] - offset[1], self.task["drop_height_m"]])
        self.right.move(point, rot, self.seeds["right"]["drop"])
        self.left.joints(self.seeds["left"]["clear"])  # out of the way while the right hand carries

    def open_right(self):
        self.right.move(grip=self.grip_cfg["open_rad"])

    def retreat_right(self):
        """Back and up: the demos end here, the hands still over the table."""
        _, approach = gripper_rotation(self.task["drop_yaw"], self.task["drop_pitch"])
        self.right.move(self.right.pos - approach * self.task["pregrasp_back_m"] + [0, 0, 0.06])
