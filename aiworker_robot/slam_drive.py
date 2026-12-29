"""The drive plan of the SLAM mapping run (job SL1), and a small client that runs it through the SG2 sim's motion service.

The plan is pure data: a list of `Move` (vx, vy, wz, duration_s), each one a `POST /base/move` body. It is built from legs
('forward', metres) and ('turn', degrees) at the base service's caps (0.1 m/s, 0.2 rad/s: `BaseConfig`), each move at most `MAX_MOVE_S` long
(the service refuses to run one longer than its `max_duration_s`, 5 s). Nothing here talks to ROS: slam_toolbox only listens, and
the base service stays the ONE writer of the base's motion (rule of docs/MAP.md: SLAM, Nav2 and teleop never publish cmd_vel).

`run_plan` arms the service, sends the moves one by one (each blocks until it ends, like `robot_move_base`), stops at the first
move that does not succeed, and always stops the base and disarms at the end. It talks to the sim's own service port only.
"""
import argparse
import json
import math
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .real.base import BaseConfig

CAPS = BaseConfig()  # the base service's own default caps (the profile's `assumed` numbers are the same)
MAX_MOVE_S = 4.0  # one move at most this long: inside the service's max_duration_s (5 s) with room for its poll
TIMEOUT_S = 30.0  # one HTTP call; a move blocks for its duration (4 s), the rest answers at once

# One lap of the mapping room (sim/scenes/sg2/mapping_room.xml): around the central block, 0.9 m from the long walls, 0.6 m from the
# shelf and 0.8 m from the east wall, starting and ending at the origin facing +x. 9.6 m of driving and five quarter turns: a loop, so
# the closing scan sees what the first one saw (loop closure) and a drift of the odometry shows.
LOOP = (('turn', 90), ('forward', 1.1), ('turn', -90), ('forward', 2.6), ('turn', -90), ('forward', 2.2), ('turn', -90),
        ('forward', 2.6), ('turn', -90), ('forward', 1.1), ('turn', -90))


@dataclass(frozen=True)
class Move:
    """One `POST /base/move` body: velocity in the base frame (m/s, m/s, rad/s) for `duration_s` seconds."""

    vx: float
    vy: float
    wz: float
    duration_s: float

    def body(self):
        return {'vx': self.vx, 'vy': self.vy, 'wz': self.wz, 'duration_s': self.duration_s}


def _split(seconds, max_move_s):
    """`seconds` cut into equal parts none longer than `max_move_s`."""
    parts = max(1, math.ceil(seconds / max_move_s - 1e-9))
    return [seconds / parts] * parts


def plan_path(legs, linear=CAPS.max_linear_m_s, angular=CAPS.max_angular_rad_s, max_move_s=MAX_MOVE_S):
    """The Moves that drive `legs`: ('forward', metres) straight ahead (negative = backwards), ('turn', degrees) on the spot (left +)."""
    if not (0 < linear <= CAPS.max_linear_m_s and 0 < angular <= CAPS.max_angular_rad_s):
        raise ValueError('speeds must be above 0 and within the base caps (%.2f m/s, %.2f rad/s)' % (CAPS.max_linear_m_s, CAPS.max_angular_rad_s))
    moves = []
    for kind, amount in legs:
        if kind == 'forward':
            sign, seconds, make = math.copysign(1.0, amount), abs(amount) / linear, lambda s, d: Move(s * linear, 0.0, 0.0, d)
        elif kind == 'turn':
            sign, seconds, make = math.copysign(1.0, amount), abs(math.radians(amount)) / angular, lambda s, d: Move(0.0, 0.0, s * angular, d)
        else:
            raise ValueError("a leg is ('forward', metres) or ('turn', degrees), got %r" % (kind,))
        moves += [make(sign, duration) for duration in _split(seconds, max_move_s) if amount]
    return moves


def poses_of(plan, start=(0.0, 0.0, 0.0), dt=2.0):
    """[(x, y, yaw)] of the base every `dt` seconds while it drives `plan` (exact for a straight line or a turn on the spot)."""
    x, y, yaw = start
    poses = [(x, y, yaw)]
    for move in plan:
        elapsed = 0.0
        while elapsed < move.duration_s - 1e-12:
            step = min(dt, move.duration_s - elapsed)
            middle = yaw + move.wz * step / 2.0  # the heading halfway through the step
            x += (move.vx * math.cos(middle) - move.vy * math.sin(middle)) * step
            y += (move.vx * math.sin(middle) + move.vy * math.cos(middle)) * step
            yaw += move.wz * step
            elapsed += step
            poses.append((x, y, yaw))
    return poses


def viewpoints_of(plan, start=(0.0, 0.0, 0.0), dt=2.0):
    """[(x, y)] where the lidar was while the base drove `plan`: what the map can have seen."""
    return [(x, y) for x, y, _ in poses_of(plan, start, dt)]


def total_seconds(plan):
    return sum(move.duration_s for move in plan)


# ----- running it -----
class DriveError(RuntimeError):
    """The service did not do what the plan asked."""


def post_json(base_url, path, body=None, timeout=TIMEOUT_S):
    """POST a JSON body to the motion service and return its JSON answer (a service that refuses answers JSON too)."""
    request = urllib.request.Request(base_url.rstrip('/') + path, data=json.dumps(body or {}).encode(), method='POST',
                                     headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return json.loads(reply.read())
    except urllib.error.HTTPError as err:
        return json.loads(err.read() or b'{}') | {'http_status': err.code}


REAL_SERVICE_PORTS = (21020, 22020)  # the real robot's API and motion service (mk/real.mk): this client never drives them


def refuse_real(base_url):
    """Raise DriveError unless `base_url` is a loopback address on a port that is not the real robot's service."""
    parts = urllib.parse.urlparse(base_url)
    if parts.hostname not in ('127.0.0.1', 'localhost', '::1'):
        raise DriveError('%s is not a loopback address: only the SG2 sim on this machine is driven' % base_url)
    if parts.port in REAL_SERVICE_PORTS:
        raise DriveError('port %s is the real robot\'s service: this client drives the sim only' % parts.port)


def run_plan(base_url, plan, log=print, post=post_json):
    """Arm, send every Move in turn, then stop the base and disarm. Returns the list of the moves' answers.

    Raises DriveError at the first move whose answer is not ok (the base is stopped and disarmed first)."""
    refuse_real(base_url)  # before the first byte is sent
    answers = []
    try:
        armed = post(base_url, '/arm')
        if not armed.get('success', False):
            raise DriveError('arm refused: %s' % armed.get('message', armed))
        for index, move in enumerate(plan, 1):
            answer = post(base_url, '/base/move', move.body())
            answers.append(answer)
            log('move %d/%d vx %.3f wz %.3f for %.2f s -> %s %s' % (index, len(plan), move.vx, move.wz, move.duration_s,
                                                                  answer.get('status'), answer.get('final')))
            if not answer.get('ok', False):
                raise DriveError('move %d of %d not ok: %s %s' % (index, len(plan), answer.get('status'), answer.get('msg')))
    finally:
        post(base_url, '/base/stop')  # whatever happened, the base ends stopped and the service disarmed
        post(base_url, '/disarm')
    return answers


def main(argv=None):
    """`python -m aiworker_robot.slam_drive --url http://127.0.0.1:9039 [--laps N] [--dry-run]`."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--url', required=True, help="the SG2 sim's motion service, e.g. http://127.0.0.1:9039 (never the real robot's)")
    parser.add_argument('--laps', type=int, default=1)
    parser.add_argument('--dry-run', action='store_true', help='print the plan and its length, send nothing')
    args = parser.parse_args(argv)
    plan = plan_path(LOOP) * args.laps
    print('%d moves, %.0f s, %.1f m' % (len(plan), total_seconds(plan), sum(abs(m.vx) * m.duration_s for m in plan)))
    if args.dry_run:
        return 0
    try:
        run_plan(args.url, plan)
    except DriveError as err:
        print('FAILED: %s' % err, file=sys.stderr)
        return 1
    print('plan done')
    return 0


if __name__ == '__main__':
    sys.exit(main())
