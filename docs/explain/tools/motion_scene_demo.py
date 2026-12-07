"""Real run for docs/explain/12_motion_and_scene.md: the skills talk to the FAKE robot service, nothing else.

Usage (from the repo root, no sim, no network; robot_body must be importable):
  PYTHONPATH=.:<robot_body checkout> python docs/explain/tools/motion_scene_demo.py
The fake server is tests/fake_motion_server.py on a free loopback port; offline_guard blocks every other socket.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests'))  # the test helpers: offline_guard, fake_motion_server
sys.path.insert(0, str(ROOT))
import offline_guard  # noqa: E402,F401  (first: no socket to anything but our own fake)
from fake_motion_server import FakeMotionTest  # noqa: E402

from aiworker_robot.skills import arm, lift, scene  # noqa: E402


class Demo(FakeMotionTest):
    def runTest(self):  # one case: FakeMotionTest gives the server, the robot and the address
        pass


def show(title, value):
    """One line of output per step."""
    print('%-34s %s' % (title, value))


def posts_of(case):
    """What the fake received on POST /command, as short text."""
    return [(m, b.get('arms', b.get('arm', b.get('targets')))) for m, b in case.robot.moves]


def main():
    case = Demo()
    case.setUp()
    robot = case.robot
    show('server', case.url)
    # 1. read the tool pose
    show('arm_pose left', arm.arm_pose(arm='left'))
    # 2. movel: read the pose, add dz, send one move_linear
    show('movel dz=-0.1', arm.movel(arm='left', dz=-0.1))
    show('  the move the server got', robot.moves[-1])
    show('  requests (GET/POST path)', [(m, p) for m, p, _ in robot.requests])
    # 3. a typo is refused before anything is sent
    before = len(robot.requests)
    show('movel with a typo (dzz)', arm.movel(arm='left', dzz=-0.1))
    show('  new requests', len(robot.requests) - before)
    # 4. a target over a limit
    show('lift 5.0 m', lift.lift(inputs=5.0))
    show('  lift joint now', robot.joints['lift_joint'])
    # 5. a move that fails on the robot side
    robot.fail_with = ('aborted', 'a joint was pushed')
    show('lift -0.1, robot blocked', lift.lift(inputs=-0.1))
    robot.fail_with = None
    # 6. the scene routes: the fake has none, so the answer is a clean failure
    show('scene_info (fake: no /scene)', scene.scene_info())
    # 7. server down
    case.set_scene_url('http://127.0.0.1:1')
    show('arm_pose, server down', arm.arm_pose(arm='left'))
    # 8. the recorded door replies (the contract of docs/http_door.md)
    rec = json.loads((ROOT / 'tests' / 'data' / 'http_door_replies.json').read_text())
    for row in rec:
        show('door %s %s' % (row['method'], row['path']), row['reply']['status'])
    case.doCleanups()


if __name__ == '__main__':
    main()
