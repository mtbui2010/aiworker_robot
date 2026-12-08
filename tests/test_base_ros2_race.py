"""Job RV1 item 1: after stop_base() the LAST Twist on /cmd_vel is zero, whichever thread was about to publish a move.

The link used to take the command under its lock and publish after letting go, and stop_base published a zero only when a move
was running. A halt between "decide" and "publish" then gave the wire order move, zero, move: the base ran on until the
controller's own cmd_vel timeout. These tests hold one publisher (the repeat thread, or the caller of send_base_velocity) at the
moment between decide and publish, halt from another thread, and check the last message. No ROS is needed: a stand-in publisher.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import threading
import types
import unittest
from unittest import mock

from aiworker_robot.real import ros2_base
from aiworker_robot.real.ros2_link import Ros2Link

RUNS = 200  # the race window is a few microseconds wide; the held publisher makes every run hit it, the loop guards the rest
HOLD_S = 0.02  # how long the held publisher waits before it goes on (the halt runs in that time)


class Wire:
    """A stand-in /cmd_vel publisher that can hold one non-zero publish of a named thread."""

    def __init__(self, hold_thread):
        self.sent, self.hold_thread = [], hold_thread
        self.held, self.release = threading.Event(), threading.Event()

    def publish(self, message):
        if threading.current_thread().name == self.hold_thread and message.linear.x and not self.held.is_set():
            self.held.set()  # this publisher has decided; the halt comes now
            self.release.wait(2)
        self.sent.append(message.linear.x)


def make_link(wire):
    link = Ros2Link({})
    link._cmd_vel, link._node = wire, object()
    link._twist_type = lambda: types.SimpleNamespace(linear=types.SimpleNamespace(), angular=types.SimpleNamespace())
    return link


class StopBaseIsTheLastWord(unittest.TestCase):
    def run_once(self, hold_thread):
        wire = Wire(hold_thread)
        link = make_link(wire)
        mover = threading.Thread(target=link._repeat_cmd_vel, name='repeat', daemon=True)
        if hold_thread == 'repeat':
            link.send_base_velocity(0.1, 0.0, 0.0, 5.0)
            mover.start()
        else:  # the caller of send_base_velocity is the held publisher
            mover = threading.Thread(target=link.send_base_velocity, args=(0.1, 0.0, 0.0, 5.0), name='send', daemon=True)
            mover.start()
        self.assertTrue(wire.held.wait(2), 'the publisher was never held')
        halt = threading.Thread(target=link.stop_base, name='halt', daemon=True)
        halt.start()
        threading.Event().wait(HOLD_S)  # the halt has run (old code) or waits for the lock (fixed code)
        wire.release.set()
        halt.join(2)
        link._base_stop.set()
        mover.join(2)
        return wire.sent

    def check(self, hold_thread):
        with mock.patch.object(ros2_base, 'PUBLISH_S', 0.001):
            for run in range(RUNS):
                sent = self.run_once(hold_thread)
                self.assertEqual(sent[-1], 0.0, 'run %d: published %s, the last message is not zero' % (run, sent))

    def test_a_halt_between_the_repeat_threads_decision_and_its_publish(self):
        self.check('repeat')

    def test_a_halt_between_send_base_velocity_and_its_publish(self):
        self.check('send')

    def test_stop_base_publishes_a_zero_even_when_no_move_runs(self):
        wire = Wire('none')
        link = make_link(wire)
        link.stop_base()
        self.assertEqual(wire.sent, [0.0])  # the thread that ended a move may not have published yet: a zero costs nothing


if __name__ == '__main__':
    unittest.main()
