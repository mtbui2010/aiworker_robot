"""Quaternion (x, y, z, w) helpers of the motion skills; angles are degrees with R = Rz * Ry * Rx; stdlib only."""
import math

GIMBAL_LIMIT = 1.0 - 1e-7  # |sin(ry)| above this: rx and rz are not separable


def quat_mul(a, b):
    """Hamilton product a * b: turn b about the fixed axes after it by a, or a by b about a's own axes."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def rotate(quat, vector):
    """`vector` turned by `quat` (a tool-frame offset becomes a base-frame offset)."""
    x, y, z, w = quat
    turned = quat_mul(quat_mul(quat, (vector[0], vector[1], vector[2], 0.0)), (-x, -y, -z, w))
    return turned[:3]


def quat_from_euler_deg(rx, ry, rz):
    """The quaternion of Rz(rz) * Ry(ry) * Rx(rx)."""
    half = [math.radians(angle) / 2.0 for angle in (rx, ry, rz)]
    qx = (math.sin(half[0]), 0.0, 0.0, math.cos(half[0]))
    qy = (0.0, math.sin(half[1]), 0.0, math.cos(half[1]))
    qz = (0.0, 0.0, math.sin(half[2]), math.cos(half[2]))
    return quat_mul(qz, quat_mul(qy, qx))


def euler_deg_from_quat(quat):
    """(rx, ry, rz) of a quaternion; at ry = +-90 deg rx is reported as 0 and rz takes the whole turn."""
    x, y, z, w = quat
    sin_ry = 2.0 * (w * y - x * z)
    if abs(sin_ry) > GIMBAL_LIMIT:
        rx, ry = 0.0, math.copysign(math.pi / 2.0, sin_ry)
        rz = math.atan2(-2.0 * (x * y - w * z), 1.0 - 2.0 * (x * x + z * z))
    else:
        rx = math.atan2(2.0 * (y * z + w * x), 1.0 - 2.0 * (x * x + y * y))
        ry = math.asin(sin_ry)
        rz = math.atan2(2.0 * (x * y + w * z), 1.0 - 2.0 * (y * y + z * z))
    return tuple(math.degrees(angle) for angle in (rx, ry, rz))
