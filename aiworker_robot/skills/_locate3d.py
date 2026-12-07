"""The centre of an object from the depth points inside its detection box; pure functions, stdlib only.

A camera sees only the surface, so the centre comes from the TOP face, which a camera above sees whole: its middle
gives x and y, its height minus the declared `top_m` gives z. The object is assumed to stand upright. What is seen
must fit the declared facts, else it is "not seen", never guessed:
  size    the top is `width_m` across (a square one up to its diagonal, turned)
  height  the top is `top_m + bottom_m` above the surface seen around it
  shape   `round` or `box`, when declared: how much of its circle the top fills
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
HEIGHT_TOL_M = 0.008    # the seen height may differ this much from the declared one
MARGIN_M = 0.01         # slack around the declared size when picking the points of one object
GROW = 0.5              # also look this share of the box outside it: does the top surface go on?
AROUND_M = 0.06         # the surface the object stands on is looked for this far beyond its half diagonal
BELOW_M = 0.05          # and at most this much lower than where it should be
MIN_SUPPORT_POINTS = 20  # fewer than this is no surface to measure a height from
ROUND_FILL = 0.9        # a disc fills about 1.0 of its circle, a square about 0.64


class NotSeen(ValueError):
    """The depth inside the box does not show this object; the message says why."""


def centre_of(shot, box, size):
    """[x, y, z] of the centre of the object in `box` ([x0, y0, x1, y1] pixels) of an rgbd_shot.

    `size` = the robot's declared facts of the object: width_m, top_m, bottom_m, shape (configs/grasp.json)."""
    return seen_top(shot, box, size)[0]


def seen_top(shot, box, size):
    """(centre as centre_of gives it, the (u, v) pixels of the top face); NotSeen when the facts do not fit."""
    seed = _seed(shot, box)
    top_z, inside = _top_face(_object_points(shot, box, seed, size))
    grown = _grown(box, GROW)
    around = [p for p in _object_points(shot, grown, seed, size) if abs(p[2] - top_z) <= TOP_BAND_M]
    if len(around) < MIN_TOP_POINTS:  # the wider box is sampled more coarsely: a sliver can drop out of it
        raise NotSeen('too few points on the top around it (%d)' % len(around))
    centre = []
    for axis, name in ((0, 'x'), (1, 'y')):
        low, high = _ends(around, axis)
        in_low, in_high = _ends(inside, axis)
        _check_extent(name, high - low, in_high - in_low, size)
        centre.append((low + high) / 2)
    _check_height(shot, grown, centre, top_z, size)
    _check_shape(around, centre, size.get('shape'))
    return centre + [top_z - size['top_m']], [(p[3], p[4]) for p in inside]


def _points(shot, box):
    """[x, y, z, u, v] of the pixels in `box` that have a depth: the base-frame point and its pixel."""
    left, upper = max(0, math.ceil(box[0])), max(0, math.ceil(box[1]))
    right, lower = min(shot['width'] - 1, math.floor(box[2])), min(shot['height'] - 1, math.floor(box[3]))
    area = max(0, right - left + 1) * max(0, lower - upper + 1)
    step = max(1, math.ceil(math.sqrt(area / MAX_PIXELS)))
    points = []
    for v in range(upper, lower + 1, step):
        for u in range(left, right + 1, step):
            depth = depth_at(shot, u, v)
            if depth is not None:
                points.append(back_project(u, v, depth, shot['intrinsics'], shot['camera_pose']) + [u, v])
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


def _check_extent(axis, around, inside, size):
    """The top must have the declared size (a square one up to turned by 45 degrees) and end where the box ends."""
    if around - inside > SIZE_TOL_M:
        raise NotSeen('the top surface goes on outside the box along %s' % axis)
    width = size['width_m']
    widest = width if size.get('shape') == 'round' else width * math.sqrt(2)  # a disc looks alike however turned
    if not width - SIZE_TOL_M <= around <= widest + SIZE_TOL_M:
        raise NotSeen('the top seen along %s is %.3f m, the object is %.3f m: hidden, cut off or not this object'
                      % (axis, around, width))


def _support_height(shot, box, centre, top_z, size):
    """The height of the surface around the object: the most common height below its top, near it."""
    height = size['top_m'] + size['bottom_m']
    reach = size['width_m'] * math.sqrt(2) / 2 + AROUND_M
    below = [p[2] for p in _points(shot, box)
             if math.hypot(p[0] - centre[0], p[1] - centre[1]) <= reach
             and top_z - height - BELOW_M <= p[2] <= top_z - HEIGHT_TOL_M]
    if len(below) < MIN_SUPPORT_POINTS:
        raise NotSeen('no surface around it to measure its height from')
    bins = {}  # 5 mm layers: the object's own sides spread over many, a surface fills one
    for z in below:
        bins.setdefault(round(z / 0.005), []).append(z)
    return median(max(bins.values(), key=len))


def _check_height(shot, box, centre, top_z, size):
    seen = top_z - _support_height(shot, box, centre, top_z, size)
    height = size['top_m'] + size['bottom_m']
    if abs(seen - height) > HEIGHT_TOL_M:
        raise NotSeen('it stands %.3f m high, the object is %.3f m' % (seen, height))


def _hull_area(points):
    """The area of the convex hull of [(x, y)] (monotone chain, then the shoelace formula)."""
    ordered = sorted(set(points))

    def half(sequence):
        chain = []
        for x, y in sequence:
            while len(chain) > 1 and ((chain[-1][0] - chain[-2][0]) * (y - chain[-2][1])
                                      <= (chain[-1][1] - chain[-2][1]) * (x - chain[-2][0])):
                chain.pop()
            chain.append((x, y))
        return chain[:-1]

    hull = half(ordered) + half(reversed(ordered))
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(hull, hull[1:] + hull[:1]))) / 2


def _check_shape(face, centre, shape):
    """A round top fills its circle, a square one does not; nothing declared = nothing checked."""
    if shape not in ('round', 'box'):
        return
    radii = sorted(math.hypot(p[0] - centre[0], p[1] - centre[1]) for p in face)
    radius = _percentile(radii, 1.0 - TRIM)
    fill = _hull_area([(p[0], p[1]) for p in face]) / (math.pi * radius ** 2)
    if (fill >= ROUND_FILL) != (shape == 'round'):
        raise NotSeen('the top is %s, the object is %s' % (('round', 'box') if fill >= ROUND_FILL else ('box', 'round')))


# ---- an object of no declared size (a free-text name): the facts come from the depth itself ----
FREE_RING_BELOW_M = 0.5  # the surface under an object is looked for this far below its seen top, at most


def seen_free(shot, box, max_size, min_height):
    """(centre, facts, pixels) of an object whose size is not declared, in `box` of an rgbd_shot; NotSeen if it is not one.

    It must stand on a surface seen around the box; the top face (its highest flat part) gives x, y and z, the height
    is the top above that surface, and the centre is half a height under the top. `facts` = {width_m (along y, the
    way the fingers close), depth_m (along x), top_m, bottom_m (both half the height), measured: True}."""
    seed = _seed(shot, box)  # a point on the object
    grown = _grown(box, GROW)
    ring = [p for p in _points(shot, grown) if not _in_box(p, box)]  # what is around the box
    support = _ring_surface(ring, seed[2], min_height)
    near = [p for p in _points(shot, box) if math.hypot(p[0] - seed[0], p[1] - seed[1]) <= max_size
            and p[2] >= support + min_height]  # above the surface and near the seed (a wall behind is out)
    top_z, inside = _top_face(near)
    around = [p for p in _points(shot, grown) if math.hypot(p[0] - seed[0], p[1] - seed[1]) <= max_size
              and abs(p[2] - top_z) <= TOP_BAND_M]
    if len(around) < MIN_TOP_POINTS:  # the wider box is sampled more coarsely: a sliver can drop out of it
        raise NotSeen('too few points on the top around it (%d)' % len(around))
    extents, centre = [], []
    for axis, name in ((0, 'x'), (1, 'y')):
        low, high = _ends(around, axis)
        in_low, in_high = _ends(inside, axis)
        if (high - low) - (in_high - in_low) > SIZE_TOL_M:  # the box cuts the top: it is not all seen
            raise NotSeen('the top surface goes on outside the box along %s' % name)
        if high - low > max_size:
            raise NotSeen('the top seen along %s is %.3f m: too large for a thing on a surface' % (name, high - low))
        extents.append(high - low)
        centre.append((low + high) / 2)
    height = top_z - support
    facts = {'width_m': round(extents[1], 4), 'depth_m': round(extents[0], 4), 'top_m': round(height / 2, 4),
             'bottom_m': round(height / 2, 4), 'measured': True}
    return centre + [round(top_z - height / 2, 4)], facts, [(p[3], p[4]) for p in inside]


def _in_box(point, box):
    """Is the pixel (u, v) of a point inside the [x0, y0, x1, y1] box?"""
    return box[0] <= point[3] <= box[2] and box[1] <= point[4] <= box[3]


def _ring_surface(ring, seed_z, min_height):
    """The height of the surface around the box: the most common 5 mm layer below the seed, or NotSeen."""
    below = [p[2] for p in ring if seed_z - FREE_RING_BELOW_M <= p[2] <= seed_z - min_height]
    if len(below) < MIN_SUPPORT_POINTS:
        raise NotSeen('no surface around it to measure its height from')
    bins = {}  # 5 mm layers: a surface fills one, the object's own sides spread over many
    for z in below:
        bins.setdefault(round(z / 0.005), []).append(z)
    return median(max(bins.values(), key=len))
