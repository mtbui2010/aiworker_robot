"""The bridge from Nav2's velocity to the base service (job NV1): the service stays the ONE writer of the base's motion.

Nav2's controller does not publish `/cmd_vel` in the sim: run_nav.sh remaps its output to `/nav_cmd_vel`, and this process is its only
listener. Each Twist becomes short `POST /base/move` steps (like a teleop does), so every rule of the base service still applies:
it needs Arm, holds the speed caps, stops by itself (watchdog) when the steps stop, and its lidar stop (0.4 m) is the last guard.

What the bridge adds, and what it never does:
  - it clips the Twist to the service's caps BEFORE it is sent, and counts and reports every cut (a cut command that reached the
    service would be answered `aborted` because the service never runs a command it had to cut);
  - a Twist older than `command_timeout_s` is no command: when Nav2 goes quiet (goal reached, goal cancelled, a crash) no new step
    is sent and the base stops within one step;
  - a Stop of the service, the e-stop, a disarm, a cancelled move or a move that finds the base busy (a second writer) HALT the bridge:
    it sends nothing more until Nav2 has been quiet for `rearm_gap_s` (a cancelled goal) and the service is armed again, and it
    asks Nav2 to cancel its goals so that "Stop" really ends the navigation;
  - it never arms, disarms or e-stops the service (that is the operator's), and it never publishes a velocity topic.
The sim only: it refuses the real robot's ports (192.168.6.2, 21020/22020), any other host, ROS domain 30 and any Zenoh setting.

    python -m aiworker_robot.nav.cmd_bridge --url http://127.0.0.1:9039 [--topic /nav_cmd_vel] [--stats FILE]
"""
import argparse
import json
import logging
import math
import os
import sys
import threading
import time
import urllib.error
import urllib.request

from ..real.base import BaseConfig, clip_velocity
from ..slam_drive import DriveError, post_json, refuse_real

LOG = logging.getLogger('aiworker_robot.nav.bridge')
STEP_S = 0.25  # one move lasts this long (inside the service's 0.3 s watchdog and its 5 s move limit)
COMMAND_TIMEOUT_S = 0.5  # a Twist older than this is no command (Nav2's controller runs at 20 Hz)
REARM_GAP_S = 1.0  # after a halt, Nav2 must be quiet this long before the bridge drives again
RETRY_S = 0.1  # wait after a step that did not move the base (idle, blocked, error): no busy loop
HTTP_TIMEOUT_S = 5.0  # one call to the service (a move blocks for its duration, 0.25 s)
DOMAIN_OF_THE_REAL_ROBOT = '30'


class ServiceError(RuntimeError):
    """The service could not be reached or did not answer."""


class NotIsolated(RuntimeError):
    """The ROS environment is not the sim's own."""


def check_environment(environ):
    """Raise NotIsolated unless `environ` is the sim's own: a domain that is not the real robot's, loopback only, no Zenoh."""
    domain = environ.get('ROS_DOMAIN_ID', '')
    if not domain or domain == DOMAIN_OF_THE_REAL_ROBOT:
        raise NotIsolated("ROS_DOMAIN_ID is '%s': not the sim's own domain" % domain)
    if environ.get('ROS_LOCALHOST_ONLY') != '1':
        raise NotIsolated('ROS_LOCALHOST_ONLY is not 1: the bridge could be heard outside this machine')
    if any(name.startswith(('ZENOH_', 'RMW_ZENOH')) for name in environ) or 'zenoh' in environ.get('RMW_IMPLEMENTATION', ''):
        raise NotIsolated('a Zenoh setting is present: the bridge could reach the real robot')


def to_move(caps, vx, vy, wz, step_s):
    """(the body of POST /base/move, the cuts as sentences) for one Twist, or None when it asks for no motion (zero or not a number)."""
    if not all(math.isfinite(value) for value in (vx, vy, wz)) or not (vx or vy or wz):
        return None
    clipped = clip_velocity(caps, vx, vy, wz)
    body = {'vx': clipped.vx, 'vy': clipped.vy, 'wz': clipped.wz, 'duration_s': min(step_s, caps.watchdog_s)}
    return body, clipped.notes


class MoveBridge:
    """Turns the latest Twist into one short move per `step()`. `service` has `safety()` and `move(body)` (HttpService, or a fake)."""

    def __init__(self, service, caps=None, step_s=STEP_S, command_timeout_s=COMMAND_TIMEOUT_S, rearm_gap_s=REARM_GAP_S,
                 clock=time.monotonic, on_halt=None):
        self.service, self.caps = service, caps or BaseConfig()
        self.step_s, self.command_timeout_s, self.rearm_gap_s = step_s, command_timeout_s, rearm_gap_s
        self.clock = clock
        self.on_halt = on_halt or (lambda reason: None)  # told once per halt: the node asks Nav2 to cancel its goals
        self._lock = threading.Lock()
        self._twist, self._twist_at = None, None  # the latest command and when it came
        self.halted = ''  # why the bridge sends nothing now; '' = running
        self._stops_seen = None  # the service's Stop counter at the last look
        self.counts = {'moves_sent': 0, 'moved': 0, 'clipped': 0, 'lidar_stops': 0, 'collisions': 0, 'faults': 0, 'errors': 0,
                       'halts': 0, 'service_clipped': 0}
        self.largest_asked_linear, self.largest_asked_angular = 0.0, 0.0
        self.last_clip = self.last_halt = self.last_block = ''

    # ----- the input: called by the ROS subscription -----
    def on_twist(self, vx, vy, wz):
        """Keep the latest command; a command after a pause of `rearm_gap_s` or more ends a halt."""
        now = self.clock()
        with self._lock:
            if self.halted and self._twist_at is not None and now - self._twist_at >= self.rearm_gap_s:
                self.halted = ''  # Nav2 stopped (its goal was cancelled) and a new goal began
                self._stops_seen = None  # the Stop that caused the halt is spent: look at the counter afresh
            self._twist, self._twist_at = (vx, vy, wz), now

    def _fresh_command(self):
        """The latest Twist when it is young enough, else None."""
        with self._lock:
            if self._twist is None or self.clock() - self._twist_at > self.command_timeout_s:
                return None
            return self._twist

    # ----- one step -----
    def step(self):
        """Send at most one move. Returns what happened: idle, halted, moved, blocked, fault or error."""
        twist = self._fresh_command()
        if twist is None or not any(twist):
            self._stops_seen = None  # nothing is moving: a Stop now ends nothing, so it must not count against the next goal
            return 'idle'
        if self.halted:
            return 'halted'
        try:
            reason = self._reason_to_halt(self.service.safety())
        except ServiceError as err:
            return self._error(err)
        if reason:
            return self._halt(reason)
        made = to_move(self.caps, *twist, self.step_s)
        if made is None:  # a Twist with a number that is not finite
            return 'idle'
        body, notes = made
        self._note_asked(twist, notes)
        try:
            reply = self.service.move(body)
        except ServiceError as err:
            return self._error(err)
        self.counts['moves_sent'] += 1
        return self._read_reply(reply)

    def _reason_to_halt(self, safety):
        """Why the bridge must not move the base now, from GET /safety, else ''."""
        stops = safety.get('stops')
        stopped = self._stops_seen is not None and stops != self._stops_seen  # a Stop since the last look (also one between two moves)
        self._stops_seen = stops
        if safety.get('estopped'):
            return 'the e-stop is latched'
        if not safety.get('armed'):
            return 'the service is disarmed (arm it first)'
        return 'the service was stopped (Stop)' if stopped else ''

    def _note_asked(self, twist, notes):
        self.largest_asked_linear = max(self.largest_asked_linear, math.hypot(twist[0], twist[1]))
        self.largest_asked_angular = max(self.largest_asked_angular, abs(twist[2]))
        if notes:
            self.counts['clipped'] += 1
            self.last_clip = '; '.join(notes)

    def _read_reply(self, reply):
        """The outcome of one move from the Result body the service answered."""
        status, code, message = reply.get('status', ''), reply.get('code', ''), reply.get('msg', '')
        if status == 'succeeded':
            self.counts['moved'] += 1
            return 'moved'
        if status == 'aborted' and code == 'blocked':
            self.last_block = message
            self.counts['lidar_stops' if message.startswith('lidar stop') else 'collisions'] += 1
            return 'blocked'
        if status == 'aborted' and code == 'software':  # the service cut the command anyway: ours matched its caps, so this is rare
            self.counts['service_clipped'] += 1
            return 'moved'
        if status == 'aborted':  # for instance no fresh lidar scan: the base does not move blind
            self.counts['faults'] += 1
            self.last_block = message
            return 'fault'
        if status == 'busy':
            return self._halt('another writer is moving the base (the service answered busy)')
        # canceled (a Stop or a disarm), estopped, rejected (disarmed) and anything unknown end the motion
        return self._halt('the service answered %s: %s' % (status or 'nothing', message))

    def _error(self, err):
        self.counts['errors'] += 1
        LOG.warning('the base service did not answer: %s', err)
        return 'error'

    def _halt(self, reason):
        with self._lock:
            already = bool(self.halted)
            self.halted = reason
        if not already:
            self.counts['halts'] += 1
            self.last_halt = reason
            LOG.warning('halted: %s', reason)
            self.on_halt(reason)
        return 'halted'

    def summary(self):
        """What the bridge did so far, for the log and the status file."""
        return dict(self.counts, halted=self.halted, last_halt=self.last_halt, last_clip=self.last_clip, last_block=self.last_block,
                    largest_asked_linear=round(self.largest_asked_linear, 4), largest_asked_angular=round(self.largest_asked_angular, 4),
                    caps={'linear': self.caps.max_linear_m_s, 'angular': self.caps.max_angular_rad_s})

    def run(self, stop):
        """Step until the Event `stop` is set; wait a little after every step that did not move the base."""
        while not stop.is_set():
            if self.step() != 'moved':
                stop.wait(RETRY_S)


# ----- the service over HTTP -----
class HttpService:
    """GET /safety and POST /base/move of the sim's motion service. It has no arm, disarm or estop: that is the operator's."""

    def __init__(self, base_url, timeout=HTTP_TIMEOUT_S):
        refuse_real(base_url)  # a loopback address on a port that is not the real robot's, or DriveError
        self.base_url, self.timeout = base_url.rstrip('/'), timeout

    def _call(self, send):
        try:
            return send()
        except (urllib.error.URLError, OSError, ValueError) as err:
            raise ServiceError(str(err)) from err

    def safety(self):
        def send():
            with urllib.request.urlopen(self.base_url + '/safety', timeout=self.timeout) as reply:
                return json.loads(reply.read())
        return self._call(send)

    def move(self, body):
        return self._call(lambda: post_json(self.base_url, '/base/move', body, self.timeout))

    def caps(self):
        """The service's own caps (GET /base/state `limits`) as a BaseConfig, so that the clip is the service's clip."""
        def send():
            with urllib.request.urlopen(self.base_url + '/base/state', timeout=self.timeout) as reply:
                return json.loads(reply.read())
        limits = self._call(send).get('limits', {})
        return BaseConfig.from_facts(limits)


# ----- the ROS side (needs rclpy: run inside the sim container, in the sim's own domain) -----
def write_stats(path, bridge):
    """Replace the status file in one step (a reader never sees half a file)."""
    temporary = path + '.tmp'
    with open(temporary, 'w', encoding='utf8') as handle:
        json.dump(dict(bridge.summary(), t=time.time()), handle)
    os.replace(temporary, path)


def cancel_goals_of_nav2(node, action_name):
    """Ask Nav2 to drop every goal of `action_name` (the CancelGoal service with a zero id = all): a Stop ends the navigation too."""
    from action_msgs.srv import CancelGoal  # noqa: PLC0415  (only where ROS is)
    client = node.create_client(CancelGoal, '%s/_action/cancel_goal' % action_name)
    if client.wait_for_service(timeout_sec=0.3):
        client.call_async(CancelGoal.Request())  # all-zero id and stamp = cancel all


def run_node(url, topic, stats_path='', action_name='/navigate_to_pose'):
    """Listen on `topic` (Twist) and drive the service until Ctrl-C."""
    import rclpy  # noqa: PLC0415  (only where ROS is)
    from geometry_msgs.msg import Twist  # noqa: PLC0415
    service = HttpService(url)
    bridge = MoveBridge(service, service.caps())
    rclpy.init()
    node = rclpy.create_node('nav_cmd_bridge')
    bridge.on_halt = lambda reason: cancel_goals_of_nav2(node, action_name)
    node.create_subscription(Twist, topic, lambda msg: bridge.on_twist(msg.linear.x, msg.linear.y, msg.angular.z), 10)
    stop = threading.Event()
    threading.Thread(target=bridge.run, args=(stop,), daemon=True).start()
    LOG.info('listening on %s, driving %s, caps %.3f m/s %.3f rad/s', topic, url, bridge.caps.max_linear_m_s, bridge.caps.max_angular_rad_s)
    try:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.5)
            if stats_path:
                write_stats(stats_path, bridge)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        LOG.info('summary %s', json.dumps(bridge.summary()))
        node.destroy_node()
        rclpy.try_shutdown()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--url', required=True, help="the SG2 sim's motion service, e.g. http://127.0.0.1:9039")
    parser.add_argument('--topic', default='/nav_cmd_vel', help="Nav2's remapped velocity output")
    parser.add_argument('--stats', default='', help='a JSON file the counts are written to every half second')
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(message)s')
    try:
        check_environment(os.environ)
        return run_node(args.url, args.topic, args.stats)
    except (NotIsolated, DriveError, ServiceError) as err:
        print('bridge refused: %s' % err, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
