"""navigate_to: drive the base to a pose of the map through Nav2 (the SG2 SIM only, job NV1).

The Map tab's goal action runs a skill with `x`, `y` (metres, the map frame) and `rz` (degrees): the MAP config's `goal` entry, e.g.
{"skill": "navigate_to", "params": {"x": "{x}", "y": "{y}", "rz": "{rz}"}} (robotapp docs/modules/map.md). This skill is what that entry
names. It does not drive anything itself: it runs `python -m aiworker_robot.nav.goal` (a NavigateToPose action client) as a child
process and reads its one JSON line. Nav2's velocity reaches the base only through aiworker_robot/nav/cmd_bridge.py and the base service,
which is the one writer: it needs Arm, holds the caps and the lidar stop, and the agent's Stop ends the motion (the skill sends the
service's Stop and interrupts the child, whose goal Nav2 then cancels).

Needs Nav2, AMCL and the bridge running (sim/scripts/run_nav.sh start) in the sim's own ROS domain: without them the answer says so.
On the real robot Nav2 is not started (docs/slam_navigation.md), so this skill is not in the real manifest's `real` set and fails there.
"""
import json
import math
import signal
import subprocess
import sys

from ._common import SkillError, answer, fail, number, skill
from ._motion_client import MotionClient, cancel_requested

POLL_S = 0.2  # how often a running goal looks at the agent's Stop
GRACE_S = 10.0  # after Stop the child gets this long to cancel its goal and print before it is ended
DEFAULT_TIMEOUT_S = 300.0  # the child gives up (and cancels the goal) after this long
MAX_TIMEOUT_S = 900.0


def _command(x, y, yaw_deg, timeout_s):
    """The child process: the goal sender of aiworker_robot/nav/goal.py, with the yaw in degrees."""
    return [sys.executable, '-m', 'aiworker_robot.nav.goal', repr(x), repr(y), repr(yaw_deg), '--degrees', '--timeout', repr(timeout_s)]


def _last_json(text):
    """The last line of `text` that is a JSON object, as a dict, or None."""
    for line in reversed(str(text).splitlines()):
        line = line.strip()
        if line.startswith('{'):
            try:
                return json.loads(line)
            except ValueError:
                return None
    return None


def _stop_service():
    """The service's own Stop (POST /stop): the bridge halts and asks Nav2 to drop its goals. Never raises."""
    try:
        MotionClient().fetch('/stop', {}, ('success', 'message'))
    except Exception:  # noqa: BLE001  (the child is interrupted anyway; the base stops by itself within the service's watchdog)
        pass


def _run(command, stopped=cancel_requested, popen=subprocess.Popen):
    """Run the child to its end; (return code, its output, whether the agent's Stop ended it). The child ends itself at its --timeout."""
    child = popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    since_stop = None  # seconds since the agent's Stop was seen; None = not stopped
    while True:
        try:
            output, _ = child.communicate(timeout=POLL_S)
            return child.returncode, output, since_stop is not None
        except subprocess.TimeoutExpired:
            pass
        if since_stop is None and stopped():
            since_stop = 0.0
            _stop_service()
            child.send_signal(signal.SIGINT)  # the child cancels its goal and prints
        elif since_stop is not None:
            since_stop += POLL_S
            if since_stop > GRACE_S:
                child.kill()  # it did not leave: end it (Nav2's goal is cancelled by the service's Stop above anyway)


@skill
def navigate_to(node=None, x=None, y=None, rz=0.0, timeout_s=DEFAULT_TIMEOUT_S):
    """Drive to (x, y) metres in the map frame, turned rz degrees (counter-clockwise from +x), through Nav2; done when within 0.15 m and 0.2 rad.

    Sim only (needs Nav2 + the bridge from sim/scripts/run_nav.sh and an armed service). Fails with the reason when Nav2 is not there,
    gives up, is stopped, or ends further from the goal than that."""
    if x is None or y is None:
        raise SkillError('navigate_to needs x and y (metres in the map frame) and rz (degrees)')
    x, y, rz = number(x, 'x'), number(y, 'y'), number(rz, 'rz')
    timeout_s = number(timeout_s, 'timeout_s')
    if not 0 < timeout_s <= MAX_TIMEOUT_S:
        raise SkillError('timeout_s must be above 0 and at most %g s' % MAX_TIMEOUT_S)
    if not all(math.isfinite(value) for value in (x, y, rz)):
        raise SkillError('x, y and rz must be finite numbers')
    _, output, cancelled = _run(_command(x, y, rz, timeout_s))
    report = _last_json(output)
    asked = {'x': x, 'y': y, 'rz': rz}
    if cancelled:
        return fail('cancelled', 'navigate_to stopped: the agent was stopped%s' % _where(report), asked=asked, nav2=report)
    if report is None:
        tail = ' | '.join(str(output).strip().splitlines()[-3:])
        return fail('hw_fault', 'navigate_to: the goal sender gave no result (is Nav2 running? sim/scripts/run_nav.sh start): %s' % tail,
                    asked=asked)
    status = report.get('status', '?')
    if status == 'succeeded' and report.get('reached'):
        return answer(True, 'navigate_to done: %.3f m and %.3f rad from the goal' % (report['error_m'], abs(report['error_rad'])),
                      asked=asked, final=report.get('final'), error_m=report['error_m'], error_rad=report['error_rad'])
    if status == 'succeeded':
        return fail('blocked', 'navigate_to: Nav2 says it arrived but the base is %.2f m and %.2f rad from the goal' % (
            report.get('error_m', float('nan')), abs(report.get('error_rad', float('nan')))), asked=asked, nav2=report)
    code_name = 'timeout' if status == 'timeout' else 'blocked'
    return fail(code_name, 'navigate_to: Nav2 ended %s (error code %s)%s' % (status, report.get('error_code', '?'), _where(report)),
                asked=asked, nav2=report)


def _where(report):
    """' at x, y' of the base when the report has it."""
    final = (report or {}).get('final')
    return '' if not final else ' at (%.2f, %.2f)' % (final['x'], final['y'])
