"""Where the bottle and the box stand in an episode: inside what the real demos showed."""
import copy

import numpy as np


def hull(points):
    """Convex hull of 2-D points, counter-clockwise."""
    pts = sorted(map(tuple, points))

    def chain(seq):
        out = []
        for p in seq:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]

    return chain(pts) + chain(pts[::-1])


def inside(point, polygon):
    return all((b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0]) >= 0
               for a, b in zip(polygon, polygon[1:] + polygon[:1]))


def bottle_xy(config, rng):
    """Uniform over the convex hull of the bottle positions of the demos; with task "bottle_jitter_m", near one of those
    positions instead, so the places keep the demos' own mean and spread."""
    positions = config["task"]["bottle_positions"]
    jitter = config["task"].get("bottle_jitter_m")
    if jitter:
        point = np.array(positions[int(rng.integers(len(positions)))]) + rng.uniform(-jitter, jitter, 2)
        point += config["task"].get("bottle_shift_m", [0.0, 0.0])
        return [round(float(v), 4) for v in point]
    polygon = hull(positions)
    low, high = np.min(positions, axis=0), np.max(positions, axis=0)
    while True:
        point = rng.uniform(low, high)
        if inside(point, polygon):
            return [round(float(v), 4) for v in point]


def box_pose(config, rng):
    ranges = config["box"]["pose_range"]
    return [round(float(rng.uniform(*ranges[key])), 4) for key in ("x", "y", "yaw")]


def day(config, seed, only=None):
    """The config of the recording day of the episode with this seed (config "days", by their shares): another lift,
    start pose, bottle places, task points and approach pace. Without days the config comes back as it is.
    `only` names one day, so that every episode is that day's; an unknown name is an error."""
    days = config.get("days")
    if only:
        days = [d for d in days or [] if d["name"] == only]
        if not days:
            raise ValueError(f"no recording day {only!r}; have {[d['name'] for d in config.get('days') or []]}")
    if not days:
        return config
    rng = np.random.default_rng([seed, 11])  # its own stream: the scene of a seed stays where it was
    shares = np.array([d["share"] for d in days], float)
    chosen = days[int(rng.choice(len(days), p=shares / shares.sum()))]
    out = copy.deepcopy(config)
    out["day"] = chosen["name"]
    out["robot"].update(chosen.get("robot", {}))
    out["task"].update(copy.deepcopy(chosen.get("task", {})))
    height_jitter = out["task"].get("grasp_height_jitter_m", 0.0)
    out["task"]["left_grasp_height_m"] += float(rng.uniform(-height_jitter, height_jitter))
    if "approach" in out["task"]:  # this episode's pace: the grasp frame of one of the day's demos
        out["task"]["approach"]["grasp_frame"] = int(rng.choice(out["task"]["approach"]["grasp_frames"]))
    return out


def from_cells(cells, size, seed):
    """A bottle place drawn uniformly inside one of the given square cells (centres), from its own stream."""
    rng = np.random.default_rng([seed, 13])
    centre = np.array(cells[int(rng.integers(len(cells)))], float)
    return [round(float(v), 4) for v in centre + rng.uniform(-size / 2, size / 2, 2)]


def scene(config, seed):
    """(bottle xy, box pose) of the episode with this seed."""
    rng = np.random.default_rng(seed)
    return bottle_xy(config, rng), box_pose(config, rng)
