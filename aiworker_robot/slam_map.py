"""Compare a saved SLAM map (map_saver_cli: .yaml + .pgm) with the true walls of a sim scene (job SL1).

Pure Python (standard library and PyYAML): it runs in the test suite, on the host and inside the container, without ROS or MuJoCo.
The true walls are the axis-aligned boxes of the scene file that reach the lidar height (the mapping room's wall_* and block_*).
The map frame of slam_toolbox starts where the robot stood, so it is the scene's world frame when the robot starts at the origin.

Two numbers say how good a map is, both with a tolerance (default 0.1 m, the owner's):
  precision  the share of occupied cells that lie within the tolerance of a true surface (a smeared or doubled wall lowers it);
  coverage   the share of the true surface that the robot could see from its path and that has an occupied cell within the tolerance
             (a missing or shifted wall lowers it).
`python -m aiworker_robot.slam_map MAP.yaml SCENE.xml` prints them and exits 1 when the map fails the thresholds.
"""
import argparse
import math
import statistics
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import yaml

LIDAR_Z = 0.344  # m, the height of the lidars above the floor (URDF lidar_l_link z 0.34432)
SAMPLE_STEP_M = 0.05  # spacing of the points taken along the true surface
TOLERANCE_M = 0.1  # the owner's: a wall within about 0.1 m of the true one
MIN_PRECISION = 0.95  # thresholds of `passes`: set after the first real runs (docs/slam_navigation.md "Done in the sim")
MIN_COVERAGE = 0.90
VISIBLE_EPSILON = 1e-6  # a point on a face is seen when the sight line first meets its box there, within this


class MapError(ValueError):
    """A map file that cannot be read as a map_saver_cli map."""


# ----- the map -----
@dataclass(frozen=True)
class OccupancyMap:
    """A map as map_saver_cli writes it: `pixels` row 0 = the TOP (largest y), `origin` = world (x, y, yaw) of the bottom-left corner."""

    resolution: float
    origin: tuple
    width: int
    height: int
    pixels: bytes
    negate: int = 0
    occupied_thresh: float = 0.65
    free_thresh: float = 0.25

    def occupancy(self, column, row):
        """The probability (0..1) that the cell is occupied, nav2's trinary reading of the pixel."""
        value = self.pixels[row * self.width + column]
        return value / 255.0 if self.negate else (255 - value) / 255.0

    def state(self, column, row):
        """'occupied', 'free' or 'unknown' for the cell at (column, row)."""
        occupied = self.occupancy(column, row)
        if occupied > self.occupied_thresh:
            return 'occupied'
        return 'free' if occupied < self.free_thresh else 'unknown'

    def cell_centre(self, column, row):
        """The world (x, y) of the centre of a cell (the map is not rotated: yaw 0 is checked when it is read)."""
        return (self.origin[0] + (column + 0.5) * self.resolution,
                self.origin[1] + (self.height - 1 - row + 0.5) * self.resolution)

    def occupied_points(self):
        """[(x, y)] of the centres of every occupied cell."""
        return [self.cell_centre(column, row) for row in range(self.height) for column in range(self.width)
                if self.state(column, row) == 'occupied']

    def counts(self):
        """{'occupied': n, 'free': n, 'unknown': n}."""
        counts = {'occupied': 0, 'free': 0, 'unknown': 0}
        for row in range(self.height):
            for column in range(self.width):
                counts[self.state(column, row)] += 1
        return counts


def read_pgm(path):
    """(width, height, bytes) of a binary PGM (P5, 8 bit), skipping the comment lines map_saver_cli writes."""
    data = Path(path).read_bytes()
    words, position = [], 0
    while len(words) < 4:  # magic, width, height, maxval
        while position < len(data) and data[position:position + 1].isspace():
            position += 1
        if data[position:position + 1] == b'#':  # a comment runs to the end of its line
            position = data.index(b'\n', position) + 1
            continue
        end = position
        while end < len(data) and not data[end:end + 1].isspace():
            end += 1
        words.append(data[position:end])
        position = end
    position += 1  # the single whitespace byte after maxval
    if words[0] != b'P5' or words[3] != b'255':
        raise MapError('%s: only 8 bit binary PGM (P5, maxval 255) is read, got %s' % (path, b' '.join(words).decode('ascii', 'replace')))
    width, height = int(words[1]), int(words[2])
    pixels = data[position:position + width * height]
    if len(pixels) != width * height:
        raise MapError('%s: %d pixels, the header says %d x %d' % (path, len(pixels), width, height))
    return width, height, pixels


def read_map(yaml_path):
    """The OccupancyMap of a map_saver_cli .yaml (its `image` is read next to it)."""
    path = Path(yaml_path)
    meta = yaml.safe_load(path.read_text(encoding='utf-8'))
    try:
        origin = tuple(float(value) for value in meta['origin'])
        resolution = float(meta['resolution'])
        image = path.parent / meta['image']
    except (KeyError, TypeError, ValueError) as err:
        raise MapError('%s: not a map file (%s)' % (path, err)) from err
    if abs(origin[2]) > 1e-6:  # robot_agent's /map snapshot refuses it too
        raise MapError('%s: the map origin is rotated (yaw %g): not read' % (path, origin[2]))
    width, height, pixels = read_pgm(image)
    return OccupancyMap(resolution, origin, width, height, pixels, int(meta.get('negate', 0)),
                        float(meta.get('occupied_thresh', 0.65)), float(meta.get('free_thresh', 0.25)))


# ----- the true walls -----
@dataclass(frozen=True)
class Box:
    """An axis-aligned box seen from above: centre and half sizes (m)."""

    name: str
    cx: float
    cy: float
    hx: float
    hy: float

    def surface_distance(self, x, y):
        """Distance from (x, y) to the outline of the box (the same inside and outside)."""
        dx, dy = abs(x - self.cx) - self.hx, abs(y - self.cy) - self.hy
        if dx > 0 or dy > 0:
            return math.hypot(max(dx, 0.0), max(dy, 0.0))
        return -max(dx, dy)  # inside: the way out through the nearest face

    def entry(self, start, end):
        """Where along the segment start -> end (0..1) it first meets the box, or None (slab method)."""
        low, high = 0.0, 1.0
        for axis, centre, half in ((0, self.cx, self.hx), (1, self.cy, self.hy)):
            delta = end[axis] - start[axis]
            near, far = centre - half - start[axis], centre + half - start[axis]
            if abs(delta) < 1e-12:  # parallel to this pair of faces
                if not near <= 0.0 <= far:
                    return None
                continue
            first, second = sorted((near / delta, far / delta))
            low, high = max(low, first), min(high, second)
            if low > high:
                return None
        return low

    def outline(self, step):
        """Points along the four edges, `step` m apart."""
        points = []
        for count, along_x in ((max(1, round(2 * self.hx / step)), True), (max(1, round(2 * self.hy / step)), False)):
            for index in range(count + 1):
                t = -1.0 + 2.0 * index / count
                if along_x:
                    points += [(self.cx + t * self.hx, self.cy - self.hy), (self.cx + t * self.hx, self.cy + self.hy)]
                else:
                    points += [(self.cx - self.hx, self.cy + t * self.hy), (self.cx + self.hx, self.cy + t * self.hy)]
        return points


def _numbers(text):
    return [float(value) for value in text.split()]


def scene_boxes(scene_path, lidar_z=LIDAR_Z):
    """The Box of every box geom placed straight in the scene file's <worldbody> that the lidar plane cuts (not the robot's include)."""
    root = ET.parse(scene_path).getroot()
    boxes = []
    for geom in root.iter('geom'):
        if geom.get('type') != 'box' or geom.get('name', '').startswith('floor') or not geom.get('size'):
            continue
        size, pos = _numbers(geom.get('size')), _numbers(geom.get('pos', '0 0 0'))
        if geom.get('quat') or geom.get('euler'):
            raise MapError('%s: box %s is rotated: only axis-aligned boxes are compared' % (scene_path, geom.get('name')))
        if abs(lidar_z - pos[2]) <= size[2]:  # the box spans the height of the lidar
            boxes.append(Box(geom.get('name', 'box'), pos[0], pos[1], size[0], size[1]))
    if not boxes:
        raise MapError('%s: no box that reaches the lidar height %.3f m' % (scene_path, lidar_z))
    return boxes


def nearest_surface(boxes, x, y):
    """Distance from (x, y) to the closest outline of `boxes`."""
    return min(box.surface_distance(x, y) for box in boxes)


def visible_surface(boxes, viewpoints, step=SAMPLE_STEP_M):
    """The points of the outlines that the lidar could see from at least one of the (x, y) viewpoints (nothing in the way)."""
    seen = []
    for box in boxes:
        for point in box.outline(step):
            if any(_sees(boxes, viewpoint, point) for viewpoint in viewpoints):
                seen.append(point)
    return seen


def _sees(boxes, viewpoint, point):
    """True when the sight line viewpoint -> point meets no box before `point` (its own box is first met at the point)."""
    for box in boxes:
        if _inside(box, viewpoint):  # standing in a solid: sees nothing
            return False
        t = box.entry(viewpoint, point)
        if t is not None and t < 1.0 - VISIBLE_EPSILON:
            return False
    return True


def _inside(box, point):
    return abs(point[0] - box.cx) < box.hx and abs(point[1] - box.cy) < box.hy


# ----- the comparison -----
@dataclass(frozen=True)
class MapScore:
    """How a map compares with the true walls (m, shares 0..1)."""

    precision: float
    coverage: float
    median_error_m: float
    p95_error_m: float
    max_error_m: float
    occupied_cells: int
    surface_points: int
    tolerance_m: float

    def passes(self, min_precision=MIN_PRECISION, min_coverage=MIN_COVERAGE):
        return self.precision >= min_precision and self.coverage >= min_coverage

    def line(self):
        return ('precision %.3f  coverage %.3f  error median %.3f m  p95 %.3f m  max %.3f m  (%d occupied cells, %d surface points, tolerance %.2f m)'
                % (self.precision, self.coverage, self.median_error_m, self.p95_error_m, self.max_error_m, self.occupied_cells,
                   self.surface_points, self.tolerance_m))


def score_points(occupied, boxes, viewpoints, tolerance=TOLERANCE_M, step=SAMPLE_STEP_M):
    """The MapScore of a list of occupied points (x, y) against the true boxes, seen from `viewpoints`."""
    errors = sorted(nearest_surface(boxes, x, y) for x, y in occupied)
    surface = visible_surface(boxes, viewpoints, step)
    covered = sum(1 for sx, sy in surface if any(math.hypot(sx - x, sy - y) <= tolerance for x, y in occupied))
    return MapScore(
        precision=sum(1 for e in errors if e <= tolerance) / len(errors) if errors else 0.0,
        coverage=covered / len(surface) if surface else 0.0,
        median_error_m=statistics.median(errors) if errors else math.inf,
        p95_error_m=errors[min(len(errors) - 1, int(0.95 * len(errors)))] if errors else math.inf,
        max_error_m=errors[-1] if errors else math.inf,
        occupied_cells=len(errors), surface_points=len(surface), tolerance_m=tolerance)


def score_map(occupancy_map, boxes, viewpoints, tolerance=TOLERANCE_M):
    """The MapScore of an OccupancyMap."""
    return score_points(occupancy_map.occupied_points(), boxes, viewpoints, tolerance)


def main(argv=None):
    """`python -m aiworker_robot.slam_map MAP.yaml SCENE.xml [--tolerance M]`: print the score; exit 1 when it fails the thresholds."""
    from .slam_drive import LOOP, plan_path, viewpoints_of  # noqa: PLC0415  (the path the robot drove: where it could see from)
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('map_yaml')
    parser.add_argument('scene_xml')
    parser.add_argument('--tolerance', type=float, default=TOLERANCE_M)
    args = parser.parse_args(argv)
    boxes = scene_boxes(args.scene_xml)
    score = score_map(read_map(args.map_yaml), boxes, viewpoints_of(plan_path(LOOP)), args.tolerance)
    print(score.line())
    print('PASS' if score.passes() else 'FAIL')
    return 0 if score.passes() else 1


if __name__ == '__main__':
    sys.exit(main())
