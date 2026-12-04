"""The object centre from the depth points inside a box: made-up scenes seen by a camera looking straight down."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

from aiworker_robot.skills import _locate3d
from aiworker_robot.skills._locate3d import NotSeen, centre_of

CUBE = {'width_m': 0.04, 'top_m': 0.02, 'bottom_m': 0.02}
WIDTH, HEIGHT = 200, 200
CAMERA_Z, TABLE_Z = 1.5, 0.72
FOCAL = 800.0  # 1 pixel = about 1 mm at the table
# straight down: picture right = +x, picture down = -y, forward = -z
POSE = {'pos': [0.5, 0.1, CAMERA_Z], 'rot': [[1, 0, 0], [0, -1, 0], [0, 0, -1]]}
INTRINSICS = {'fx': FOCAL, 'fy': FOCAL, 'cx': 99.5, 'cy': 99.5}
WHOLE = [0, 0, WIDTH, HEIGHT]


def _in_circle(x, y, x_low, x_high, y_low):
    """Inside the circle that fills the square footprint starting at (x_low, y_low)."""
    radius = (x_high - x_low) / 2
    return (x - x_low - radius) ** 2 + (y - y_low - radius) ** 2 <= radius ** 2


def shot_of(tops):
    """A shot of flat tops [(x_low, x_high, y_low, y_high, z[, 'round'])] above the table; the highest one wins."""
    depth = []
    for v in range(HEIGHT):
        for u in range(WIDTH):
            seen = CAMERA_Z - TABLE_Z
            for x_low, x_high, y_low, y_high, z, *shape in tops:
                away = CAMERA_Z - z
                x = POSE['pos'][0] + (u - 99.5) / FOCAL * away
                y = POSE['pos'][1] - (v - 99.5) / FOCAL * away
                if x_low <= x <= x_high and y_low <= y <= y_high and (not shape or _in_circle(x, y, x_low, x_high, y_low)):
                    seen = min(seen, away)
            depth.append(seen)
    return {'width': WIDTH, 'height': HEIGHT, 'depth_m': depth, 'intrinsics': INTRINSICS, 'camera_pose': POSE}


def top(x, y, z, size_x=0.04, size_y=0.04):
    return (x - size_x / 2, x + size_x / 2, y - size_y / 2, y + size_y / 2, z)


def box_around(shot_top):
    """The pixel box of a top, as a detector would give it."""
    away = CAMERA_Z - shot_top[4]
    us = [99.5 + (x - POSE['pos'][0]) / away * FOCAL for x in shot_top[:2]]
    vs = [99.5 - (y - POSE['pos'][1]) / away * FOCAL for y in shot_top[2:4]]
    return [min(us), min(vs), max(us), max(vs)]


class CentreTest(unittest.TestCase):
    def assert_centre(self, got, want, delta=0.003):
        for value, expected in zip(got, want):
            self.assertAlmostEqual(value, expected, delta=delta, msg=(got, want))

    def test_the_centre_is_half_a_height_under_the_top_face(self):
        cube = top(0.52, 0.12, 0.76)
        self.assert_centre(centre_of(shot_of([cube]), box_around(cube), CUBE), [0.52, 0.12, 0.74])

    def test_table_pixels_in_a_loose_box_do_not_move_the_centre(self):
        cube = top(0.52, 0.12, 0.76)
        left, upper, right, lower = box_around(cube)
        loose = [left - 12, upper - 12, right + 12, lower + 12]
        self.assert_centre(centre_of(shot_of([cube]), loose, CUBE), [0.52, 0.12, 0.74])

    def test_stray_points_above_the_object_are_rejected(self):
        cube = top(0.52, 0.12, 0.76)
        shot = shot_of([cube])
        left, upper, right, lower = [int(v) for v in box_around(cube)]
        for step in range(8):  # a few flying pixels near the camera
            shot['depth_m'][(upper + 3 + step) * WIDTH + left + 3 + step] = 0.3
        self.assert_centre(centre_of(shot, box_around(cube), CUBE), [0.52, 0.12, 0.74])

    def test_no_depth_in_the_box_is_not_seen(self):
        shot = shot_of([])
        shot['depth_m'] = [0.0] * (WIDTH * HEIGHT)
        with self.assertRaises(NotSeen):
            centre_of(shot, WHOLE, CUBE)

    def test_a_box_outside_the_picture_is_not_seen(self):
        with self.assertRaises(NotSeen):
            centre_of(shot_of([]), [300, 300, 320, 320], CUBE)

    def test_a_half_hidden_top_is_not_guessed(self):
        half = top(0.52, 0.12, 0.76, size_x=0.018)
        with self.assertRaises(NotSeen):
            centre_of(shot_of([half]), box_around(half), CUBE)

    def test_a_top_much_larger_than_the_object_is_not_it(self):
        slab = top(0.52, 0.12, 0.76, size_x=0.12, size_y=0.12)
        with self.assertRaises(NotSeen):
            centre_of(shot_of([slab]), box_around(slab), CUBE)

    def test_a_thin_top_that_the_coarser_wide_sampling_misses_is_not_seen_not_a_crash(self):
        box = [int(v) for v in box_around(top(0.52, 0.12, 0.76))]
        for parity in (0, 1):  # the wide sampling takes every second pixel: one of the two is missed whole
            shot = shot_of([])
            for column in (box[0] + 10 + parity, box[0] + 14 + parity):
                for v in range(box[1], box[3] + 1):
                    shot['depth_m'][v * WIDTH + column] = CAMERA_Z - 0.76
            with mock.patch.object(_locate3d, 'MAX_PIXELS', 3000), self.assertRaises(NotSeen):
                centre_of(shot, box, CUBE)


if __name__ == '__main__':
    unittest.main()
