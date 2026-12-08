"""Job SL1, pure part 1: reading a map_saver_cli map and comparing it with the true walls of the mapping room. No ROS, no MuJoCo."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import tempfile
import unittest
from pathlib import Path

from aiworker_robot import slam_drive, slam_map

ROOT = Path(__file__).resolve().parents[1]
ROOM = ROOT / 'sim' / 'scenes' / 'sg2' / 'mapping_room.xml'
RESOLUTION = 0.05
UNKNOWN_PIXEL = 128  # a grey that the thresholds 0.65 / 0.25 call unknown (only the occupied cells count in the score)
ORIGIN = (-2.0, -2.5)  # the bottom-left corner of the maps these tests draw: the room is x -1.6..3.4, y -2..2


def write_map(directory, cells, name='room', width=120, height=100, origin=ORIGIN, extra=''):
    """A map_saver_cli pair (yaml + P5 pgm) with the cells {(column, row): 'occupied'|'free'} set, everything else unknown (128)."""
    pixels = bytearray([UNKNOWN_PIXEL] * (width * height))
    for (column, row), state in cells.items():
        pixels[row * width + column] = 0 if state == 'occupied' else 254
    (directory / (name + '.pgm')).write_bytes(b'P5\n# CREATOR: test\n%d %d\n255\n' % (width, height) + bytes(pixels))
    (directory / (name + '.yaml')).write_text(
        'image: %s.pgm\nmode: trinary\nresolution: %g\norigin: [%g, %g, 0]\nnegate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.25\n%s'
        % (name, RESOLUTION, origin[0], origin[1], extra))
    return directory / (name + '.yaml')


def cell_of(x, y, height=100, origin=ORIGIN):
    """The (column, row) of the cell that holds the world point (x, y)."""
    return int((x - origin[0]) // RESOLUTION), height - 1 - int((y - origin[1]) // RESOLUTION)


def perfect_cells(boxes, shift=(0.0, 0.0)):
    """The cells of every true outline point, moved by `shift`: a map of the room as a perfect lidar would draw it."""
    return {cell_of(x + shift[0], y + shift[1]): 'occupied' for box in boxes for x, y in box.outline(0.02)}


class ReadMap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_a_map_saver_pair_is_read_with_its_comment_line(self):
        yaml_path = write_map(self.dir, {(3, 2): 'occupied', (4, 2): 'free'})
        grid = slam_map.read_map(yaml_path)
        self.assertEqual((grid.width, grid.height, grid.resolution), (120, 100, RESOLUTION))
        self.assertEqual([grid.state(3, 2), grid.state(4, 2), grid.state(5, 2)], ['occupied', 'free', 'unknown'])

    def test_row_zero_is_the_top_and_the_origin_is_the_bottom_left(self):
        grid = slam_map.read_map(write_map(self.dir, {}))
        self.assertEqual(grid.cell_centre(0, 99), (ORIGIN[0] + 0.025, ORIGIN[1] + 0.025))  # bottom-left cell
        self.assertAlmostEqual(grid.cell_centre(0, 0)[1], ORIGIN[1] + 99.5 * RESOLUTION)

    def test_negate_swaps_the_meaning_of_the_pixel(self):
        yaml_path = write_map(self.dir, {(1, 1): 'occupied'})
        text = yaml_path.read_text().replace('negate: 0', 'negate: 1')
        yaml_path.write_text(text)
        grid = slam_map.read_map(yaml_path)
        self.assertEqual(grid.state(1, 1), 'free')  # pixel 0 with negate = a free cell

    def test_a_rotated_origin_is_refused(self):
        yaml_path = write_map(self.dir, {})
        yaml_path.write_text(yaml_path.read_text().replace('origin: [-2, -2.5, 0]', 'origin: [-2, -2.5, 0.5]'))
        with self.assertRaises(slam_map.MapError):
            slam_map.read_map(yaml_path)

    def test_a_short_pgm_is_refused(self):
        yaml_path = write_map(self.dir, {})
        (self.dir / 'room.pgm').write_bytes(b'P5\n120 100\n255\n' + b'\x00' * 10)
        with self.assertRaises(slam_map.MapError):
            slam_map.read_map(yaml_path)


class TrueWalls(unittest.TestCase):
    def setUp(self):
        self.boxes = {box.name: box for box in slam_map.scene_boxes(ROOM)}

    def test_the_room_has_four_walls_and_three_blocks(self):
        self.assertEqual(sorted(self.boxes), ['block_centre', 'block_corner', 'block_shelf',
                                              'wall_east', 'wall_north', 'wall_south', 'wall_west'])

    def test_the_inner_faces_of_the_walls_are_where_the_scene_file_header_says(self):
        wall = self.boxes
        self.assertAlmostEqual(wall['wall_north'].cy - wall['wall_north'].hy, 2.0)
        self.assertAlmostEqual(wall['wall_south'].cy + wall['wall_south'].hy, -2.0)
        self.assertAlmostEqual(wall['wall_west'].cx + wall['wall_west'].hx, -1.6)
        self.assertAlmostEqual(wall['wall_east'].cx - wall['wall_east'].hx, 3.4)

    def test_a_box_below_the_lidar_plane_is_not_a_wall(self):
        with tempfile.TemporaryDirectory() as tmp:
            scene = Path(tmp) / 's.xml'
            scene.write_text('<mujoco><worldbody><geom name="wall_a" type="box" size="1 0.1 0.5" pos="0 0 0.5"/>'
                             '<geom name="mat" type="box" size="1 1 0.001" pos="0 0 0.001"/></worldbody></mujoco>')
            self.assertEqual([box.name for box in slam_map.scene_boxes(scene)], ['wall_a'])

    def test_a_rotated_box_is_refused_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            scene = Path(tmp) / 's.xml'
            scene.write_text('<mujoco><worldbody><geom name="wall_a" type="box" size="1 0.1 0.5" pos="0 0 0.5" euler="0 0 30"/></worldbody></mujoco>')
            with self.assertRaises(slam_map.MapError):
                slam_map.scene_boxes(scene)

    def test_distance_to_the_outline_is_the_same_inside_and_outside(self):
        box = slam_map.Box('b', 0.0, 0.0, 1.0, 0.5)
        self.assertAlmostEqual(box.surface_distance(2.0, 0.0), 1.0)
        self.assertAlmostEqual(box.surface_distance(0.9, 0.0), 0.1)  # inside, 0.1 from the east face
        self.assertAlmostEqual(box.surface_distance(2.0, 1.5), math.hypot(1.0, 1.0))  # off a corner

    def test_the_far_side_of_a_block_is_not_visible_from_the_other_side(self):
        block = slam_map.Box('b', 0.0, 0.0, 0.5, 0.5)
        seen = slam_map.visible_surface([block], [(-3.0, 0.0)], 0.1)
        self.assertTrue(seen)
        self.assertTrue(all(x <= 0.0 + 1e-9 or abs(y) >= 0.5 - 1e-9 for x, y in seen), 'a point behind the block was called visible')
        self.assertFalse(any(abs(x - 0.5) < 1e-9 and abs(y) < 0.4 for x, y in seen))

    def test_a_wall_behind_a_block_is_hidden_from_the_viewpoint(self):
        block = slam_map.Box('b', 0.0, 0.0, 0.5, 0.5)
        wall = slam_map.Box('wall', 3.0, 0.0, 0.05, 2.0)
        seen = slam_map.visible_surface([block, wall], [(-3.0, 0.0)], 0.1)
        self.assertFalse(any(abs(x - 2.95) < 1e-9 and abs(y) < 0.4 for x, y in seen))  # the wall's near face right behind the block
        self.assertTrue(any(abs(x - 2.95) < 1e-9 and abs(y) > 1.5 for x, y in seen))  # its ends are in the open


class CompareWithTheRoom(unittest.TestCase):
    """The map comparison: a perfect map passes, and each way a map can be wrong makes it fail."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.boxes = slam_map.scene_boxes(ROOM)
        self.views = slam_drive.viewpoints_of(slam_drive.plan_path(slam_drive.LOOP))

    def score(self, cells):
        return slam_map.score_map(slam_map.read_map(write_map(self.dir, cells)), self.boxes, self.views)

    def test_a_perfect_map_scores_one(self):
        score = self.score(perfect_cells(self.boxes))
        self.assertGreater(score.precision, 0.97)  # a cell is 0.05 m wide: a few sit just over the 0.1 m line at corners
        self.assertGreater(score.coverage, 0.97)
        self.assertLess(score.median_error_m, 0.04)
        self.assertTrue(score.passes())

    def test_a_map_shifted_by_a_quarter_metre_fails(self):
        score = self.score(perfect_cells(self.boxes, shift=(0.25, 0.0)))
        self.assertFalse(score.passes())
        self.assertLess(score.coverage, 0.9)

    def test_a_map_shifted_by_five_centimetres_still_passes(self):
        self.assertTrue(self.score(perfect_cells(self.boxes, shift=(0.05, -0.05))).passes())

    def test_a_doubled_wall_lowers_the_precision(self):
        cells = perfect_cells(self.boxes)
        cells.update(perfect_cells(self.boxes, shift=(0.0, 0.3)))  # every wall drawn twice, the second 0.3 m off
        score = self.score(cells)
        self.assertLess(score.precision, 0.9)
        self.assertFalse(score.passes())

    def test_a_missing_wall_lowers_the_coverage(self):
        boxes = [box for box in self.boxes if box.name != 'wall_east']
        score = self.score(perfect_cells(boxes))
        self.assertLess(score.coverage, 0.9)
        self.assertGreater(score.precision, 0.97)  # what is drawn is right
        self.assertFalse(score.passes())

    def test_an_empty_map_scores_zero_not_an_error(self):
        score = self.score({})
        self.assertEqual((score.precision, score.coverage, score.occupied_cells), (0.0, 0.0, 0))
        self.assertFalse(score.passes())


if __name__ == '__main__':
    unittest.main()
