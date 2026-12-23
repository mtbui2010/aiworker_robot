"""Where the bottle and the box stand in an episode: inside what the real demos showed."""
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
    """Uniform over the convex hull of the bottle positions of the demos."""
    positions = config["task"]["bottle_positions"]
    polygon = hull(positions)
    low, high = np.min(positions, axis=0), np.max(positions, axis=0)
    while True:
        point = rng.uniform(low, high)
        if inside(point, polygon):
            return [round(float(v), 4) for v in point]


def box_pose(config, rng):
    ranges = config["box"]["pose_range"]
    return [round(float(rng.uniform(*ranges[key])), 4) for key in ("x", "y", "yaw")]


def scene(config, seed):
    """(bottle xy, box pose) of the episode with this seed."""
    rng = np.random.default_rng(seed)
    return bottle_xy(config, rng), box_pose(config, rng)
