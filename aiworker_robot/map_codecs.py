"""Decoder of the SLAM map topic for robot_agent's topic agent (named by configs/site_connections.yaml, entry `map`).

`decode_occupancy_grid` turns one nav_msgs/OccupancyGrid into the dict robot_agent's `POST /map/snapshot` reads
(`robot_agent/api/map.py::_grid_of`): the cells as a (height, width) int array (row 0 = the BOTTOM of the map, as in the message,
-1 unknown, 0 free, 100 occupied) and the `info` the snapshot needs (resolution, size, origin position and the origin's yaw as z, w).
It only reads attributes, so it needs no rclpy and is tested with plain objects. Same shape as the `decode_func` of the kcare robot's
`/map` connection, which is why the Map tab's "Update map" works on it unchanged.
"""
import numpy


def decode_occupancy_grid(msg):
    """nav_msgs/OccupancyGrid -> {'grid': int16 (height, width), 'info': {resolution, width, height, origin}}."""
    info = msg.info
    grid = numpy.asarray(msg.data, dtype=numpy.int16).reshape(info.height, info.width)  # int8 -1 is kept as -1
    origin = info.origin
    return {'grid': grid,
            'info': {'resolution': float(info.resolution), 'width': int(info.width), 'height': int(info.height),
                     'origin': {'position': {'x': float(origin.position.x), 'y': float(origin.position.y)},
                                'orientation': {'z': float(origin.orientation.z), 'w': float(origin.orientation.w)}}}}
