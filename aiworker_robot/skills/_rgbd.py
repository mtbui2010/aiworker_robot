"""From a pixel of an RGB-D shot to a point in the robot base frame; pure functions, stdlib only.

Conventions of GET /rgbd (docs/api.md):
  pixel      u right, v down; whole numbers are pixel centres, (0, 0) is the top left pixel
  depth      metres along the camera's optical axis (not along the ray); 0 = no measurement
  intrinsics {'fx', 'fy', 'cx', 'cy'} in pixels
  pose       {'pos': [x, y, z], 'rot': 3x3 rows}: the camera in the base frame; its axes (the columns of rot) are
             x picture-right, y picture-down, z forward
"""
import base64
import math
import sys
import zlib
from array import array

DEPTH_ENCODING = 'zlib+float32le'  # row-major, top row first


def back_project(u, v, depth_m, intrinsics, camera_pose):
    """The point [x, y, z] (metres, base frame) seen at pixel (u, v) at depth `depth_m`.

    ValueError without a usable depth (None, 0, negative, not finite): there is no point to report."""
    if depth_m is None or not math.isfinite(depth_m) or depth_m <= 0:
        raise ValueError('no depth at pixel (%s, %s): %r' % (u, v, depth_m))
    # the pinhole model, in the camera's own axes
    in_camera = ((u - intrinsics['cx']) / intrinsics['fx'] * depth_m,
                 (v - intrinsics['cy']) / intrinsics['fy'] * depth_m,
                 depth_m)
    # turn into the base axes, then move by the camera position
    return [position + sum(r * c for r, c in zip(row, in_camera))
            for position, row in zip(camera_pose['pos'], camera_pose['rot'])]


def depth_at(shot, u, v):
    """The depth in metres at the pixel nearest to (u, v); None outside the picture or without a measurement."""
    column, row = math.floor(u + 0.5), math.floor(v + 0.5)  # whole numbers are pixel centres
    if not (0 <= column < shot['width'] and 0 <= row < shot['height']):
        return None
    depth = shot['depth_m'][row * shot['width'] + column]
    return depth if depth > 0 else None


def decode_depth(packed, width, height):
    """array('f') of width*height depths from the reply's {'encoding', 'unit', 'data'}; ValueError if it does not fit."""
    if packed.get('encoding') != DEPTH_ENCODING or packed.get('unit') != 'm':
        raise ValueError('unknown depth encoding %r in %r' % (packed.get('encoding'), packed.get('unit')))
    try:
        raw = zlib.decompress(base64.b64decode(packed['data']))
    except zlib.error as exc:
        raise ValueError('the depth data is damaged: %s' % exc) from exc
    needed = 4 * width * height  # float32: four bytes a pixel
    if len(raw) != needed:
        raise ValueError('the depth has %d bytes, a %dx%d picture needs %d' % (len(raw), width, height, needed))
    depths = array('f', raw)
    if sys.byteorder == 'big':  # the wire order is little endian
        depths.byteswap()
    return depths
