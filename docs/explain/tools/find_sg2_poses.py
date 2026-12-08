"""How the SG2 poses `pick_ready` and `work_ready` of profile/ffw_sg2.yaml were found (kinematics on the URDF only).

For each pose and arm: seven joint angles inside the URDF limits (0.3 rad margin), the tool point at a target in front of
the base (lift at home), the approach axis (arm link7 -> end effector) at a target direction, elbow bent, pulled weakly to a
nominal bent posture; of 60 random starts the solution with the largest smallest singular value of the 6x7 Jacobian wins.
Nothing here was measured on the robot. Needs numpy and scipy. Run: python docs/explain/tools/find_sg2_poses.py
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from aiworker_robot.urdf_kinematics import UrdfModel  # noqa: E402  (path is set just above)

model = UrdfModel.from_file(ROOT / 'profile' / 'ffw_sg2' / 'ffw_sg2_follower.urdf')

LIMITS = {  # the URDF limits, the same numbers as profile/ffw_sg2.yaml
    'l': [(-3.14, 3.14), (0.0, 3.14), (-3.14, 3.14), (-2.9361, 1.0786), (-3.14, 3.14), (-1.57, 1.57), (-1.5804, 1.8201)],
    'r': [(-3.14, 3.14), (-3.14, 0.0), (-3.14, 3.14), (-2.9361, 1.0786), (-3.14, 3.14), (-1.57, 1.57), (-1.8201, 1.5804)],
}
NOMINAL = {'l': [0.0, 0.5, 0.0, -1.6, 0.0, 0.5, 0.0], 'r': [0.0, -0.5, 0.0, -1.6, 0.0, 0.5, 0.0]}  # weak pull
TARGETS = {  # tool point (m, URDF root frame, left arm; the right one mirrors y), approach direction
    'work_ready': ((0.40, 0.20, 0.95), (0.0, 0.0, -1.0)),
    'pick_ready': ((0.45, 0.20, 1.05), (0.6, 0.0, -0.8)),
}
MARGIN = 0.3  # rad kept to every joint limit


def names(arm):
    """The seven joint names of an arm ('l' or 'r')."""
    return ['arm_%s_joint%d' % (arm, i) for i in range(1, 8)]


def tool_state(arm, q):
    """(tool position, approach unit vector) for 7 joint values."""
    values = dict(zip(names(arm), q))
    tip = np.array(model.forward('end_effector_%s_link' % arm, values)[0])
    wrist = np.array(model.forward('arm_%s_link7' % arm, values)[0])
    return tip, (tip - wrist) / np.linalg.norm(tip - wrist)


def rotation(arm, q):
    """3x3 rotation matrix of the tool link."""
    x, y, z, w = model.forward('end_effector_%s_link' % arm, dict(zip(names(arm), q)))[1]
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def jacobian(arm, q):
    """Geometric 6x7 Jacobian by finite differences: tool position rows, then angular velocity rows."""
    base_tip, _ = tool_state(arm, q)
    base_rot = rotation(arm, q)
    columns = []
    for i in range(7):
        step = np.array(q, dtype=float)
        step[i] += 1e-6
        tip, _ = tool_state(arm, step)
        delta = rotation(arm, step) @ base_rot.T  # the small rotation this step made
        omega = np.array([delta[2, 1] - delta[1, 2], delta[0, 2] - delta[2, 0], delta[1, 0] - delta[0, 1]]) / 2.0
        columns.append(np.concatenate([(tip - base_tip) / 1e-6, omega / 1e-6]))
    return np.array(columns).T


def solve(arm, target, seed):
    """Least squares on the tool point (mm) and the approach axis, with a weak pull to the nominal posture."""
    tip_goal, dir_goal = (np.array(v) for v in target)
    dir_goal = dir_goal / np.linalg.norm(dir_goal)
    low = np.array([a + MARGIN for a, _ in LIMITS[arm]])
    high = np.array([b - MARGIN for _, b in LIMITS[arm]])
    nominal = np.clip(np.array(NOMINAL[arm]), low, high)

    def residual(q):
        tip, direction = tool_state(arm, q)
        return np.concatenate([(tip - tip_goal) * 1000.0, (direction - dir_goal) * 1000.0, 4.0 * (q - nominal)])

    return least_squares(residual, np.clip(seed, low, high), bounds=(low, high), xtol=1e-12, ftol=1e-12).x


def report(arm, q, target):
    """The numbers of one solution: tool point, error, axis, singular values, margin to the limits."""
    tip, direction = tool_state(arm, q)
    sv = np.linalg.svd(jacobian(arm, q), compute_uv=False)
    margins = [min(v - a, b - v) for v, (a, b) in zip(q, LIMITS[arm])]
    goal_dir = np.array(target[1]) / np.linalg.norm(target[1])
    return {
        'q': [round(float(v), 3) for v in q], 'tip': [round(float(v), 4) for v in tip],
        'tip_err_mm': round(float(np.linalg.norm(tip - np.array(target[0])) * 1000), 3),
        'dir_err_deg': round(float(np.degrees(np.arccos(np.clip(direction @ goal_dir, -1, 1)))), 3),
        'sigma_min': round(float(sv.min()), 4), 'cond': round(float(sv.max() / sv.min()), 2),
        'min_margin_rad': round(float(min(margins)), 3),
    }


def main():
    """Print the best solution of every pose and arm."""
    rng = np.random.default_rng(7)  # fixed seed: the same answer every run
    for pose, (tip_left, approach) in TARGETS.items():
        for arm, sign in (('l', 1.0), ('r', -1.0)):
            target = ((tip_left[0], sign * tip_left[1], tip_left[2]), approach)
            lows = np.array([a for a, _ in LIMITS[arm]])
            highs = np.array([b for _, b in LIMITS[arm]])
            best = None
            for _ in range(60):
                seed = rng.uniform(lows, highs)
                seed[3] = rng.uniform(-2.4, -0.9)  # elbow bent
                info = report(arm, solve(arm, target, seed), target)
                if info['tip_err_mm'] > 1.0 or info['dir_err_deg'] > 0.5 or info['q'][3] > -0.8:
                    continue  # not reached, or the elbow is not bent
                if best is None or info['sigma_min'] > best['sigma_min']:
                    best = info
            print(pose, arm, json.dumps(best))


if __name__ == '__main__':
    main()
