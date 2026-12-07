"""The Map tab's MAP group of the workbench (docs/sim_bar.md): the picture, its pixel <-> world transform, the places.

No MuJoCo: the table and the items are read from the scene file itself (sim/scenes/workbench_pick_place.xml), so a number
that drifts from the scene fails here.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from aiworker_robot import map_frame, site
from aiworker_robot.configs import tasks

ROOT = Path(__file__).resolve().parents[1]
SCENE_FILE = ROOT / 'sim' / 'scenes' / (tasks.ENV_SCENE + '.xml')
PICTURE = ROOT / 'aiworker_robot' / 'configs' / 'map' / 'topdown.png'
try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:  # the pixel tests skip
    HAVE_PIL = False
KNOWN_STARTS = {'pick_cube': (0.68, 0.22), 'pick_cylinder': (0.75, 0.08), 'pick_block': (0.82, 0.30)}  # the owner's three


def png_size(path):
    """(width, height) of a PNG from its header: no imaging library needed."""
    head = path.read_bytes()[:24]
    assert head[:8] == b'\x89PNG\r\n\x1a\n', 'not a PNG'
    return struct.unpack('>II', head[16:24])


class MapGroupTest(unittest.TestCase):
    def setUp(self):
        self.scene = map_frame.read_scene(SCENE_FILE)
        self.frame = tasks.MAP['image']['frame']

    def test_the_sim_bar_agent_is_declared(self):
        self.assertEqual(tasks.MAP['sim'], {'agent': 'sim_command'})

    def test_the_picture_is_a_site_file_with_the_frame_in_the_map_tabs_terms(self):
        image = tasks.MAP['image']
        self.assertEqual(image['file'], 'map/topdown.png')
        self.assertEqual(sorted(self.frame), ['height', 'origin', 'resolution', 'width'])

    def test_the_frame_is_what_the_scene_file_gives(self):
        self.assertEqual(self.frame, map_frame.frame_of(self.scene['bench'], tasks.MAP_MARGIN_M, self.frame['resolution']))

    def test_the_picture_file_has_the_size_the_frame_says(self):
        self.assertEqual(png_size(PICTURE), (self.frame['width'], self.frame['height']))

    def test_the_three_known_items_land_inside_the_picture_on_the_table(self):
        bench = self.scene['bench']
        for name, (x, y) in KNOWN_STARTS.items():
            self.assertEqual(self.scene['objects'][name][:2], (x, y), name)  # the scene file still says so
            col, row = map_frame.to_pixel(self.frame, x, y)
            self.assertTrue(0 <= col < self.frame['width'] and 0 <= row < self.frame['height'], (name, col, row))
            self.assertLessEqual(abs(x - bench['centre'][0]), bench['half'][0], name)  # on the table top
            self.assertLessEqual(abs(y - bench['centre'][1]), bench['half'][1], name)
            wx, wy = map_frame.to_world(self.frame, col + 0.5, row + 0.5)  # the pixel's centre is back within one pixel
            self.assertLess(abs(wx - x), self.frame['resolution'], name)
            self.assertLess(abs(wy - y), self.frame['resolution'], name)

    def test_x_runs_to_the_right_and_y_up_the_picture(self):
        left, top = map_frame.to_pixel(self.frame, 0.5, 0.3)
        right, bottom = map_frame.to_pixel(self.frame, 1.0, -0.3)
        self.assertGreater(right, left)  # more x: further right
        self.assertGreater(bottom, top)  # less y: further down (row 0 is the largest y)

    def test_the_places_are_surfaces_at_the_declared_points_on_the_table(self):
        bench = self.scene['bench']
        surfaces = {s['name']: s for s in tasks.MAP['surfaces']}
        for place, entry in tasks.ENV.items():
            self.assertEqual(surfaces[place]['centre'], [entry['point']['x'], entry['point']['y']], place)
            self.assertEqual(surfaces[place]['height'], entry['point']['z'], place)
            col, row = map_frame.to_pixel(self.frame, *surfaces[place]['centre'])
            self.assertTrue(0 <= col < self.frame['width'] and 0 <= row < self.frame['height'], place)
            self.assertLessEqual(abs(entry['point']['x'] - bench['centre'][0]), bench['half'][0], place)
            self.assertLessEqual(abs(entry['point']['y'] - bench['centre'][1]), bench['half'][1], place)

    def test_the_bench_is_a_surface_of_the_size_in_the_scene_file(self):
        bench = self.scene['bench']
        top = next(s for s in tasks.MAP['surfaces'] if s['name'] == 'workbench')
        self.assertEqual(top['centre'], list(bench['centre']))
        self.assertEqual(top['size'], [2 * bench['half'][0], 2 * bench['half'][1]])
        self.assertAlmostEqual(top['height'], bench['top_z'])

    def test_the_green_mat_is_drawn_where_the_scene_file_has_it(self):
        mat = self.scene['mat']
        surface = next(s for s in tasks.MAP['surfaces'] if s['name'] == 'green mat')
        self.assertEqual(surface['centre'], list(mat['centre']))
        self.assertEqual(surface['size'], [2 * mat['half'][0], 2 * mat['half'][1]])

    def test_every_number_says_where_it_comes_from(self):
        self.assertIn('source', tasks.MAP['image'])
        self.assertTrue(all(s.get('source') or s.get('assumed') for s in tasks.MAP['surfaces']))

    def test_the_robot_is_shown_where_the_pose_agent_says(self):
        self.assertEqual(tasks.MAP['pose']['agent'], 'sim_pose')
        self.assertNotIn('goal', tasks.MAP)  # the robot has no base: the map is for looking, a click does not move it

    @unittest.skipUnless(HAVE_PIL, 'needs PIL')
    def test_the_mat_pixel_is_green_and_the_table_pixel_is_wood(self):
        from PIL import Image
        picture = Image.open(PICTURE).convert('RGB')
        mat = next(s for s in tasks.MAP['surfaces'] if s['name'] == 'green mat')
        red, green, blue = picture.getpixel(tuple(int(v) for v in map_frame.to_pixel(self.frame, *mat['centre'])))
        self.assertTrue(green > red and green > blue, (red, green, blue))
        red, green, blue = picture.getpixel(tuple(int(v) for v in map_frame.to_pixel(self.frame, 1.1, 0.5)))
        self.assertTrue(red > green > blue, (red, green, blue))  # wood: 0.72 0.55 0.35

    @unittest.skipUnless(HAVE_PIL, 'needs PIL')
    def test_no_robot_part_hides_the_table_and_no_item_is_painted_in(self):
        from PIL import Image
        picture = Image.open(PICTURE).convert('RGB')
        for name, (x, y) in KNOWN_STARTS.items():  # the items are drawn live from `state`, not in the picture
            red, green, blue = picture.getpixel(tuple(int(v) for v in map_frame.to_pixel(self.frame, x, y)))
            self.assertTrue(red > green > blue and green > 100, (name, red, green, blue))  # still wood


class SiteFolderTest(unittest.TestCase):
    def test_the_site_gets_the_picture_where_robot_agent_serves_site_files(self):
        with tempfile.TemporaryDirectory() as run_dir:
            config_dir = site.write_site(run_dir)
            written = config_dir / 'locations' / site.SITE / tasks.MAP['image']['file']
            self.assertEqual(written.read_bytes(), PICTURE.read_bytes())

    def test_the_map_group_is_the_one_robot_agent_reads(self):
        try:
            from robot_agent.core.config_manager import ConfigManager
        except ImportError:
            self.skipTest('robot_agent is not importable')
        with tempfile.TemporaryDirectory() as run_dir:
            config_dir = site.write_site(run_dir)
            manager = ConfigManager(config_dir / 'locations' / site.SITE, 'aiworker_robot', common_dir=config_dir / 'common')
            manager.load_saved()
            self.assertEqual(manager.get('MAP'), tasks.MAP)


if __name__ == '__main__':
    unittest.main()
