"""Job SL1: the map the SLAM run saved (sim/maps/mapping_room.yaml + .pgm) is the room's walls within the owner's 0.1 m. No ROS needed.

The map was made in the container aiworker_jazzy by sim/scripts/run_slam.sh and aiworker_robot.slam_drive (commands and numbers in
docs/slam_navigation.md "Done in the sim"): ROBOTIS's slam_toolbox yaml, the sim's odometry off by +3 % on distances and +4 % on turns
(plus 1 % noise), one lap of LOOP. This test reads the saved files and compares them with the scene's true boxes; run the same check on
a fresh map with `python -m aiworker_robot.slam_map sim/maps/<name>.yaml sim/scenes/sg2/mapping_room.xml`.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from aiworker_robot import slam_drive, slam_map

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / 'sim' / 'maps' / 'mapping_room.yaml'
ROOM = ROOT / 'sim' / 'scenes' / 'sg2' / 'mapping_room.xml'
WALL_TOLERANCE_M = 0.1  # the brief of job SL1


class SavedMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grid = slam_map.read_map(MAP)
        cls.boxes = slam_map.scene_boxes(ROOM)
        cls.views = slam_drive.viewpoints_of(slam_drive.plan_path(slam_drive.LOOP))
        cls.score = slam_map.score_map(cls.grid, cls.boxes, cls.views, WALL_TOLERANCE_M)

    def test_every_occupied_cell_is_within_ten_centimetres_of_a_true_wall(self):
        self.assertLessEqual(self.score.max_error_m, WALL_TOLERANCE_M, self.score.line())
        self.assertGreaterEqual(self.score.precision, 0.999, self.score.line())

    def test_the_walls_the_robot_could_see_are_in_the_map(self):
        self.assertGreaterEqual(self.score.coverage, slam_map.MIN_COVERAGE, self.score.line())

    def test_the_map_has_the_resolution_of_the_yaml_and_a_free_inside(self):
        self.assertAlmostEqual(self.grid.resolution, 0.05)
        counts = self.grid.counts()
        self.assertGreater(counts['free'], 4000)  # about 5 m x 4 m of floor at 0.05 m cells = 8000, less the blocks and what was not seen
        self.assertGreater(counts['occupied'], 300)

    def test_the_map_is_the_room_not_a_smear(self):
        occupied = self.grid.occupied_points()
        xs, ys = [p[0] for p in occupied], [p[1] for p in occupied]
        self.assertAlmostEqual(min(xs), -1.65, delta=0.1)  # the west wall's outer face is -1.7: the lidar sees the inner one at -1.6
        self.assertAlmostEqual(max(xs), 3.4, delta=0.1)
        self.assertAlmostEqual(min(ys), -2.0, delta=0.1)
        self.assertAlmostEqual(max(ys), 2.0, delta=0.1)

    def test_the_command_line_check_passes_on_it(self):
        self.assertEqual(slam_map.main([str(MAP), str(ROOM)]), 0)

    def test_the_same_map_with_its_origin_moved_by_twenty_centimetres_fails_the_check(self):
        with tempfile.TemporaryDirectory() as tmp:  # a copy: the saved map is never edited
            shutil.copyfile(MAP.with_suffix('.pgm'), Path(tmp) / MAP.with_suffix('.pgm').name)
            meta = yaml.safe_load(MAP.read_text())
            meta['origin'][0] += 0.2
            (Path(tmp) / MAP.name).write_text(yaml.safe_dump(meta))
            self.assertEqual(slam_map.main([str(Path(tmp) / MAP.name), str(ROOM)]), 1)


if __name__ == '__main__':
    unittest.main()
