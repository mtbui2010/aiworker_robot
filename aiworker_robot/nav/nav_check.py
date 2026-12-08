"""Measure a navigation run in the SG2 sim (job NV1): reach a goal, end a run with Stop or disarm, meet an obstacle.

    python -m aiworker_robot.nav.nav_check reach X Y YAW --url http://127.0.0.1:9041 [--stats FILE]
    python -m aiworker_robot.nav.nav_check stop X Y YAW --url ... --after 20 --how stop|disarm
    python -m aiworker_robot.nav.nav_check obstacle X Y YAW --url ...          (the scene has a box that the saved map does not know)

Run inside the sim container with Nav2 and the bridge up (sim/scripts/run_nav.sh start; the numbers of docs/slam_navigation.md came from it).
It ARMS the service for the run (an operator's act, said on the first line) and always disarms at the end. While the goal runs a thread reads
GET /base/state every half second: the pose it reports is the sim's odometry, which is the TRUE pose when the sim runs without
ODOM_BIAS/ODOM_NOISE (the report says which pose it is). The last line is one JSON object; exit 0 when the scenario's own claim held.
The pure part (samples, summary, verdicts) is tested without ROS; only `run` needs rclpy.
"""
import argparse
import json
import math
import os
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass

from . import cmd_bridge
from . import goal as goal_tools
from ..slam_drive import post_json, refuse_real

SAMPLE_EVERY_S = 0.5
STOP_SAMPLE_EVERY_S = 0.1  # a Stop or a disarm must be seen to a tenth of a second (job NV2: "stood still within 0.3 s")
REST_SPEED_M_S = 0.002  # below this the base counts as standing still
SETTLE_S = 6.0  # keep watching this long after a Stop or a disarm
HOWS = {'stop': '/stop', 'disarm': '/disarm'}  # the e-stop latches a file shared by the services of this host: not tried on a live sim


@dataclass(frozen=True)
class Sample:
    """The base at time `t` (seconds): the odometry pose, its speed over the ground and the nearest lidar return (None: nothing in range)."""

    t: float
    x: float
    y: float
    yaw: float
    speed: float
    near: object


def sample_period(kind, requested=None):
    """Seconds between two readings of the base: the one asked for, else 0.1 s for a Stop run and 0.5 s for the others."""
    if requested is None:
        return STOP_SAMPLE_EVERY_S if kind == 'stop' else SAMPLE_EVERY_S
    if requested <= 0:
        raise ValueError('the sample period must be positive, got %r' % (requested,))
    return requested


def sample_of(body, t):
    """A Sample from the body of GET /base/state."""
    pose, velocity, near = body['pose'], body['velocity'], body.get('nearest_obstacle')
    return Sample(t, pose['x'], pose['y'], pose['yaw'], math.hypot(velocity['vx'], velocity['vy']),
                  None if near is None else near['distance_m'])


def summarize(samples):
    """Path length (m), duration (s), top speed (m/s) and the closest lidar return (m, None when there never was one)."""
    if not samples:
        return {'path_m': 0.0, 'duration_s': 0.0, 'max_speed_m_s': 0.0, 'min_near_m': None}
    path = sum(math.hypot(b.x - a.x, b.y - a.y) for a, b in zip(samples, samples[1:]))
    nears = [s.near for s in samples if s.near is not None]
    return {'path_m': path, 'duration_s': samples[-1].t - samples[0].t, 'max_speed_m_s': max(s.speed for s in samples),
            'min_near_m': min(nears) if nears else None}


def moved_after(samples, t_event):
    """How far (m) the base went between the first sample at or after `t_event` and the last one."""
    later = [s for s in samples if s.t >= t_event]
    return math.hypot(later[-1].x - later[0].x, later[-1].y - later[0].y) if later else 0.0


def stopped_within(samples, t_event):
    """Seconds from `t_event` to the first sample at rest after it, or None when the base never stood still."""
    for s in samples:
        if s.t > t_event and s.speed <= REST_SPEED_M_S:
            return s.t - t_event
    return None


def judge_reach(goal, final):
    """The error of the final Sample to the goal (x, y, yaw) and whether it is within 0.15 m and 0.2 rad."""
    distance, turn = goal_tools.pose_error(goal, (final.x, final.y, final.yaw))
    return {'error_m': distance, 'error_rad': turn, 'reached': goal_tools.reached(distance, turn)}


# ----- the run (needs rclpy and the service) -----
def _get(url, path):
    with urllib.request.urlopen(url + path, timeout=5) as reply:
        return json.loads(reply.read())


class Sampler(threading.Thread):
    """Reads the base state every `period` seconds until `stop_event` is set."""

    def __init__(self, url, started, period=SAMPLE_EVERY_S):
        super().__init__(daemon=True)
        self.url, self.started, self.samples, self.stop_event, self.last_limit = url, started, [], threading.Event(), None
        self.period = period

    def run(self):
        while not self.stop_event.is_set():
            try:
                body = _get(self.url, '/base/state')
                self.samples.append(sample_of(body, time.monotonic() - self.started))
                self.last_limit = body.get('last_limit') or self.last_limit
            except OSError:
                pass  # one missed reading is a gap in the table, not a failure of the run
            self.stop_event.wait(self.period)


def _bridge_counts(path):
    try:
        with open(path, encoding='utf8') as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def run(args):
    """One scenario; the report as a dict."""
    refuse_real(args.url)
    cmd_bridge.check_environment(os.environ)  # the sim's own ROS domain, loopback, no Zenoh
    started = time.monotonic()
    print('arming the service at %s for this run (disarmed again at the end)' % args.url, flush=True)
    armed = post_json(args.url, '/arm')
    if not armed.get('success'):
        return {'error': 'arm refused: %s' % armed.get('message', armed), 'ok': False}
    sampler = Sampler(args.url, started, sample_period(args.kind, getattr(args, 'sample_every', None)))
    sampler.start()
    before = _bridge_counts(args.stats)
    event_at = []
    if args.kind == 'stop':
        def end_the_run():
            time.sleep(args.after)
            event_at.append(time.monotonic() - started)
            post_json(args.url, HOWS[args.how])
        threading.Thread(target=end_the_run, daemon=True).start()
    try:
        goal_args = argparse.Namespace(x=args.x, y=args.y, yaw=args.yaw, frame='map', timeout=args.timeout)
        navigation = goal_tools.send_goal(goal_args)
        time.sleep(SETTLE_S if args.kind == 'stop' else 2.0)  # whatever the base still does after Nav2 is done shows here
    finally:
        sampler.stop_event.set()
        sampler.join(2.0)
        post_json(args.url, '/stop')
        post_json(args.url, '/disarm')
    return report_of(args, navigation, sampler, event_at, before, _bridge_counts(args.stats))


def report_of(args, navigation, sampler, event_at, before, after):
    """The report of a finished scenario (pure: samples and counts in, verdicts out)."""
    goal = (args.x, args.y, args.yaw)
    samples = sampler.samples
    report = {'kind': args.kind, 'goal': {'x': args.x, 'y': args.y, 'yaw': args.yaw}, 'nav2': navigation, **summarize(samples),
              'pose_source': 'sim odometry (= the true pose only when the sim runs without ODOM_BIAS / ODOM_NOISE)',
              'last_limit': sampler.last_limit}
    counts = {key: after.get(key, 0) - before.get(key, 0) for key in ('moves_sent', 'clipped', 'lidar_stops', 'collisions', 'halts')}
    report['bridge'] = dict(counts, largest_asked_linear=after.get('largest_asked_linear'), largest_asked_angular=after.get('largest_asked_angular'),
                            last_halt=after.get('last_halt'), last_clip=after.get('last_clip'))
    if not samples:
        return dict(report, ok=False, error='the base state could not be read')
    final = samples[-1]
    report['final'] = {'x': final.x, 'y': final.y, 'yaw': final.yaw}
    report.update(judge_reach(goal, final))
    if args.kind == 'reach':
        report['ok'] = bool(report['reached']) and navigation.get('status') == 'succeeded'
    elif args.kind == 'stop':
        gone = moved_after(samples, event_at[0] + 1.0) if event_at else None
        report.update(event=args.how, event_at_s=event_at[0] if event_at else None,
                      stood_still_after_s=stopped_within(samples, event_at[0]) if event_at else None, moved_after_event_m=gone)
        report['ok'] = bool(event_at) and report['stood_still_after_s'] is not None and gone <= 0.01 and navigation.get('status') != 'succeeded'
    else:
        report['acted'] = who_acted(report, navigation)
        report['ok'] = report['acted'] != 'collision' and (report['min_near_m'] is None or report['min_near_m'] > 0.0)
    return report


def who_acted(report, navigation):
    """What kept the base off the obstacle: the lidar stop of the service, a collision, a detour that reached the goal, or Nav2's own stop."""
    bridge = report['bridge']
    if bridge['collisions']:
        return 'collision'
    if bridge['lidar_stops']:
        return 'lidar_stop'
    if report['reached']:
        return 'detour'
    return 'nav2_stopped' if navigation.get('status') in ('aborted', 'canceled', 'timeout') else 'none'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('kind', choices=('reach', 'stop', 'obstacle'))
    parser.add_argument('x', type=float)
    parser.add_argument('y', type=float)
    parser.add_argument('yaw', type=float)
    parser.add_argument('--url', required=True, help="the sim's motion service, e.g. http://127.0.0.1:9041")
    parser.add_argument('--stats', default='', help="the bridge's counts file (run_nav.sh writes sim/out/nav_bridge.json)")
    parser.add_argument('--after', type=float, default=20.0, help='stop: seconds after the goal was sent')
    parser.add_argument('--how', choices=sorted(HOWS), default='stop', help='stop: end the run with /stop or /disarm')
    parser.add_argument('--timeout', type=float, default=240.0, help='seconds to wait for Nav2')
    parser.add_argument('--sample-every', type=float, default=None, help='seconds between two readings of the base (default 0.1 for stop, else 0.5)')
    args = parser.parse_args(argv)
    report = run(args)
    print(json.dumps(report))
    return 0 if report.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
