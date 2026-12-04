"""The centre of an object from the depth points inside its detection box; pure functions, stdlib only.

A camera sees only the surface, so the centre comes from the TOP face, which a camera above sees whole: its middle
gives x and y, its height minus the declared `top_m` gives z. The object is assumed to stand upright; its footprint
is the declared `width_m` on both sides (square or round). What does not fit those sizes is "not seen", never guessed.
"""
import math
from statistics import median

from aiworker_robot.skills._rgbd import back_project, depth_at

MAX_PIXELS = 40000      # a larger box is sampled, to bound the time in plain Python
TOP_PERCENTILE = 0.98   # the top of the object, ignoring the highest 2 % of points (stray depth)
TOP_BAND_M = 0.004      # points this close to the top height belong to the top face
TRIM = 0.01             # share of the top points dropped at each end of x and y (stray depth)
MIN_TOP_POINTS = 20     # fewer than this is no surface
SIZE_TOL_M = 0.012      # the seen top may differ this much from the declared size
MARGIN_M = 0.01         # slack around the declared size when picking the points of one object
GROW = 0.5              # also look this share of the box outside it: does the top surface go on?


class NotSeen(ValueError):
    """The depth inside the box does not show this object; the message says why."""


def centre_of(shot, box, size):
    """[x, y, z] of the centre of the object in `box` ([x0, y0, x1, y1] pixels) of an rgbd_shot.

    `size` = the robot's declared facts of the object: width_m, top_m, bottom_m (configs/grasp.json)."""
    seed = _seed(shot, box)
    top_z, inside = _top_face(_object_points(shot, box, seed, size))
    grown = _grown(box, GROW)
    around = [p for p in _object_points(shot, grown, seed, size) if abs(p[2] - top_z) <= TOP_BAND_M]
    centre = []
    for axis, name in ((0, 'x'), (1, 'y')):
        low, high = _ends(around, axis)
        in_low, in_high = _ends(inside, axis)
        _check_extent(name, high - low, in_high - in_low, size['width_m'])
        centre.append((low + high) / 2)
    return centre + [top_z - size['top_m']]


def _points(shot, box):
    """The base-frame points of the pixels in `box` that have a depth."""
    left, upper = max(0, math.ceil(box[0])), max(0, math.ceil(box[1]))
    right, lower = min(shot['width'] - 1, math.floor(box[2])), min(shot['height'] - 1, math.floor(box[3]))
    area = max(0, right - left + 1) * max(0, lower - upper + 1)
    step = max(1, math.ceil(math.sqrt(area / MAX_PIXELS)))
    points = []
    for v in range(upper, lower + 1, step):
        for u in range(left, right + 1, step):
            depth = depth_at(shot, u, v)
            if depth is not None:
                points.append(back_project(u, v, depth, shot['intrinsics'], shot['camera_pose']))
    return points


def _grown(box, share):
    """The box with `share` of its width / height added on every side."""
    more_x, more_y = share * (box[2] - box[0]), share * (box[3] - box[1])
    return [box[0] - more_x, box[1] - more_y, box[2] + more_x, box[3] + more_y]


def _seed(shot, box):
    """A point on the object: the median of the middle half of the box."""
    middle = _points(shot, _grown(box, -0.25))
    if not middle:
        raise NotSeen('no depth inside the box')
    return [median(point[axis] for point in middle) for axis in range(3)]


def _object_points(shot, box, seed, size):
    """The points of `box` that can belong to the object around `seed`: neighbours and far background are left out."""
    reach = size['width_m'] * math.sqrt(2) + MARGIN_M  # corner to corner
    height = size['top_m'] + size['bottom_m'] + MARGIN_M
    return [point for point in _points(shot, box)
            if math.hypot(point[0] - seed[0], point[1] - seed[1]) <= reach and abs(point[2] - seed[2]) <= height]


def _percentile(ordered, share):
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def _ends(points, axis):
    """(low, high) of one coordinate with the stray ends trimmed."""
    ordered = sorted(point[axis] for point in points)
    return _percentile(ordered, TRIM), _percentile(ordered, 1.0 - TRIM)


def _top_face(points):
    """(height of the top face, its points)."""
    if not points:
        raise NotSeen('no depth on the object')
    high = _percentile(sorted(point[2] for point in points), TOP_PERCENTILE)
    level = median(point[2] for point in points if abs(point[2] - high) <= TOP_BAND_M)
    face = [point for point in points if abs(point[2] - level) <= TOP_BAND_M]
    if len(face) < MIN_TOP_POINTS:
        raise NotSeen('too few points on the top (%d)' % len(face))
    return level, face


def _check_extent(axis, around, inside, width):
    """The top must have the declared size (up to turned by 45 degrees) and end where the box ends."""
    if around - inside > SIZE_TOL_M:
        raise NotSeen('the top surface goes on outside the box along %s' % axis)
    if not width - SIZE_TOL_M <= around <= width * math.sqrt(2) + SIZE_TOL_M:
        raise NotSeen('the top seen along %s is %.3f m, the object is %.3f m: hidden, cut off or not this object'
                      % (axis, around, width))
