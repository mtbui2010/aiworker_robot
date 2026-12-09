"""The TELEOP group lists `leader_follow` (the dashboard's Leader follow card), and robot_teleop's follow profile names the topics the SG2 sim takes (TS1).

robot_teleop is a sibling repo: found by ROBOT_TELEOP_DIR, else the importable one, else ../robot_teleop; a test that needs its `leader_follow`
profile section skips with a note when it is not there (the section lives on robot_teleop's follow branch until that is merged).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib.util
import os
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

from aiworker_robot import profile  # noqa: E402
from aiworker_robot.configs import tasks  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def teleop_folder():
    """The folder that holds robot_teleop's package and its profiles, or None."""
    if os.environ.get('ROBOT_TELEOP_DIR'):
        return Path(os.environ['ROBOT_TELEOP_DIR'])
    spec = importlib.util.find_spec('robot_teleop')
    return Path(spec.origin).parents[1] if spec and spec.origin else ROOT.parent / 'robot_teleop'


def follow_section():
    """The `leader_follow` parameters of robot_teleop's ffw_sg2 robot layer, or None when the repo or the section is not there."""
    path = (teleop_folder() / 'profiles' / 'robots' / 'ffw_sg2.yaml')
    if not path.is_file():
        return None
    return (yaml.safe_load(path.read_text(encoding='utf-8')).get('leader_follow') or {}).get('ros__parameters')


class FollowEntryTest(unittest.TestCase):
    def test_the_group_lists_the_follow_function_after_the_leader_function(self):
        entries = {f['name']: f['label'] for f in tasks.TELEOP['functions']}  # the entries the dashboard is told about
        self.assertEqual(list(entries), ['leader', 'leader_follow'])
        self.assertEqual(entries['leader_follow'], 'Leader follow')

    def test_robot_agent_reads_the_follow_function_with_the_default_topics(self):
        from robot_agent.core import teleop
        row = {f['name']: f for f in teleop._functions(tasks.TELEOP)}['leader_follow']  # robot_agent's own parsing of the group
        self.assertEqual((row['label'], row['state_topic'], row['command_topic']),
                         ('Leader follow', '/teleop/leader_follow/state', '/teleop/leader_follow/command'))

    def test_the_name_is_the_one_robot_teleop_publishes(self):
        try:
            from robot_teleop import follow_core  # sibling repo, optional here
        except ImportError:
            self.skipTest('robot_teleop (with leader_follow) is not importable')
        self.assertIn(follow_core.NAME, [f['name'] for f in tasks.TELEOP['functions']])


@needs_body
class FollowTopicsMatchTheSimTest(unittest.TestCase):
    """The follower command topics of robot_teleop's profile are the ones the SG2 sim's bridge listens on (robot_body's contract from profile/ffw_sg2.yaml)."""

    def test_command_streams_are_the_controller_topics_of_the_sim(self):
        from robot_body.simros import contract
        section = follow_section()
        if section is None:
            self.skipTest('robot_teleop profiles/robots/ffw_sg2.yaml has no leader_follow section here (ROBOT_TELEOP_DIR names a checkout that has)')
        sim = contract.expected_commands(profile.load_body('ffw_sg2'))  # {topic: message type} the bridge subscribes to
        streams = dict(item.split('=', 1) for item in section['command_streams'])  # {stream name: topic} the follow node publishes
        self.assertTrue(streams)
        for stream, topic in streams.items():
            if topic.startswith('/leader/'):  # real-robot follower topics (read from the robot); the sim has its own
                continue
            self.assertIn(topic, sim, f'the sim does not listen on the {stream} command topic {topic}')

    def test_every_followed_joint_belongs_to_the_controller_of_its_stream(self):
        section = follow_section()
        if section is None:
            self.skipTest('robot_teleop has no leader_follow section here')
        owned = profile.load_body('ffw_sg2').contract['controllers'].value  # {controller: [joints]}
        for item in section['command_stream_joints']:
            stream, _, joints = item.partition('=')
            self.assertLessEqual(set(joints.split(',')), set(owned[f'{stream}_controller']), stream)


if __name__ == '__main__':
    unittest.main()
