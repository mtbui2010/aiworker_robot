"""The `vla_bin` skill: a served pi0.5 policy drives the two SG2 arms. A fake server and a fake robot I/O: nothing here can reach a robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

import numpy as np

from aiworker_robot.skills import vla_bin

CHUNK = 6  # actions in one fake chunk
START = np.array([0.84, 0.59, 0.33, -2.26, 0.41, 0.31, -0.51, 0.04,
                  0.84, -0.59, -0.34, -2.26, -0.41, 0.21, 0.48, 0.05], dtype=np.float32)  # inside the trained start range


class FakeChunk:
    def __init__(self, actions):
        self.actions = actions
        self.n_action_steps = len(actions)
        self.roundtrip_ms = 1.0


class FakeClient:
    """Stands in for vlaserve's PolicyClient: a chunk that stays near the state it was asked with."""

    def __init__(self, action_dim=16, state_dim=16, step=0.001, fail_load=None, jump=0.0):
        self.spec_dict = {'spec': {'action_dim': action_dim, 'state_dim': state_dim, 'cameras': ['head', 'wrist_l', 'wrist_r']},
                          'license_warning': None}
        self.step, self.fail_load, self.jump = step, fail_load, jump
        self.asked = []

    def load(self):
        if self.fail_load:
            raise self.fail_load
        return {}

    def spec(self):
        return self.spec_dict

    def reset(self):
        pass

    def act(self, images, state=None, task=None, **_):
        self.asked.append({'images': sorted(images), 'task': task})
        base = np.asarray(state, dtype=np.float32)
        actions = np.stack([base + self.step * (i + 1) for i in range(CHUNK)])
        actions[:, 0] += self.jump
        return FakeChunk(actions)

    def close(self):
        pass


class FakeIO:
    """Stands in for the robot: fixed camera frames, a state that follows what was sent."""

    def __init__(self, state=START):
        self.state = np.array(state, dtype=np.float32)
        self.sent = []
        self.holds = 0

    def hold(self):
        self.holds += 1

    def read_state(self):
        return self.state.copy()

    def read(self):
        frames = {'head': np.zeros((480, 848, 3), np.uint8), 'wrist_l': np.zeros((640, 480, 3), np.uint8),
                  'wrist_r': np.zeros((640, 480, 3), np.uint8)}
        return {'images': frames, 'state': self.state.copy()}

    def send(self, action):
        self.sent.append(np.array(action))
        self.state = np.array(action, dtype=np.float32)


def run(client=None, io=None, **params):
    """The skill with its two hooks replaced; returns (result, client, io)."""
    client, io = client or FakeClient(), io or FakeIO()
    params.setdefault('seconds', 1.0)
    with mock.patch.object(vla_bin, 'make_client', return_value=client), mock.patch.object(vla_bin, 'robot_io', return_value=io):
        return vla_bin.vla_bin(None, **params), client, io


class Prompt(unittest.TestCase):
    def test_the_trained_prompt_is_accepted(self):
        self.assertEqual(vla_bin.check_prompt('bin the bottle'), 'bin the bottle')

    def test_another_prompt_is_refused_not_guessed(self):
        with self.assertRaises(vla_bin.SkillError):
            vla_bin.check_prompt('open the drawer')


class StartPose(unittest.TestCase):
    def test_a_pose_inside_the_trained_range_has_no_problem(self):
        self.assertEqual(vla_bin.start_pose_problems(START), [])

    def test_a_joint_far_from_every_start_is_named(self):
        far = START.copy()
        far[3] += 1.0
        problems = vla_bin.start_pose_problems(far)
        self.assertEqual(len(problems), 1)
        self.assertIn('arm_l_joint4', problems[0])

    def test_a_state_of_the_wrong_size_is_a_problem(self):
        self.assertTrue(vla_bin.start_pose_problems(START[:7]))


class Limits(unittest.TestCase):
    def test_a_step_is_cut_to_the_speed_limit(self):
        current = np.zeros(16, np.float32)
        target = np.full(16, 0.5, np.float32)
        out = vla_bin.limit_action(target, current, fps=15.0)
        self.assertTrue(np.all(out[:7] <= vla_bin.CONFIG['arm_speed_limit'] / 15.0 + 1e-6))
        self.assertTrue(np.all(out > 0))  # it still moves towards the target

    def test_a_target_far_from_the_arm_stops_the_run(self):
        current = np.zeros(16, np.float32)
        target = current.copy()
        target[2] = vla_bin.CONFIG['max_jump'] + 0.1
        with self.assertRaises(vla_bin.JumpTooBig):
            vla_bin.limit_action(target, current, fps=15.0)

    def test_the_gripper_has_its_own_faster_limit(self):
        current = np.zeros(16, np.float32)
        target = current.copy()
        target[7] = 0.05
        out = vla_bin.limit_action(target, current, fps=15.0)
        self.assertAlmostEqual(float(out[7]), 0.05, places=5)  # a gripper step of 0.05 is below its limit


def _has_vlaserve():
    try:
        vla_bin.vlaserve_client()
        return True
    except vla_bin.SkillError:
        return False


@unittest.skipUnless(_has_vlaserve(), 'vlaserve client not installed and no checkout next to this repo')
class Skill(unittest.TestCase):
    def test_a_wrong_prompt_fails_and_nothing_is_asked_or_sent(self):
        result, client, io = run(inputs='open the drawer')
        self.assertFalse(result['isdone'])
        self.assertEqual((client.asked, io.sent), ([], []))

    def test_the_prompt_is_the_inputs_parameter_as_robot_agent_passes_it(self):
        # robot_agent turns `vla_bin::bin the bottle` and `vla_bin::inputs="bin the bottle"` into inputs='bin the bottle'
        result, client, _ = run(inputs='bin the bottle', execute=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(client.asked[0]['task'], 'bin the bottle')

    def test_no_inputs_means_the_trained_prompt(self):
        result, client, _ = run(execute=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(client.asked[0]['task'], 'bin the green bottle')

    def test_the_old_name_prompt_is_refused_so_a_typo_never_runs_the_wrong_task(self):
        result, client, io = run(prompt='bin the bottle')
        self.assertFalse(result['isdone'])
        self.assertEqual((client.asked, io.sent), ([], []))

    def test_a_dry_run_asks_the_policy_and_sends_nothing(self):
        result, client, io = run(execute=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(io.sent, [])
        self.assertGreaterEqual(len(client.asked), 1)
        self.assertEqual(client.asked[0]['task'], 'bin the green bottle')
        self.assertEqual(client.asked[0]['images'], ['head', 'wrist_l', 'wrist_r'])
        self.assertTrue(result['dry_run'])

    def test_execute_is_the_default_and_sends_actions_in_order(self):
        result, _, io = run(require_done=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertFalse(result['dry_run'])
        self.assertGreater(len(io.sent), 3)
        self.assertTrue(all(a.shape == (16,) for a in io.sent))

    def test_an_arm_not_at_a_start_pose_is_refused_before_any_command(self):
        far = START.copy()
        far[3] += 1.0
        result, client, io = run(io=FakeIO(far))
        self.assertFalse(result['isdone'])
        self.assertIn('arm_l_joint4', result['msg'])
        self.assertEqual((client.asked, io.sent), ([], []))

    def test_a_dry_run_does_not_need_the_start_pose(self):
        far = START.copy()
        far[3] += 1.0
        result, _, io = run(io=FakeIO(far), execute=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(io.sent, [])

    def test_a_policy_of_another_size_is_refused(self):
        result, _, io = run(client=FakeClient(action_dim=7))
        self.assertFalse(result['isdone'])
        self.assertIn('action_dim', result['msg'])
        self.assertEqual(io.sent, [])

    def test_a_server_that_cannot_be_reached_fails_with_its_message(self):
        result, _, io = run(client=FakeClient(fail_load=ConnectionError('refused')))
        self.assertFalse(result['isdone'])
        self.assertIn('refused', result['msg'])
        self.assertEqual(io.sent, [])

    def test_a_chunk_that_jumps_stops_the_run_before_the_arm_moves(self):
        result, _, io = run(client=FakeClient(jump=1.0))
        self.assertFalse(result['isdone'])
        self.assertIn('far', result['msg'])
        self.assertEqual(io.sent, [])

    def test_a_stop_of_the_agent_ends_the_run_with_the_cancelled_code(self):
        with mock.patch.object(vla_bin, 'cancel_requested', return_value=True):
            result, _, io = run(seconds=5.0)
        self.assertFalse(result['isdone'])
        self.assertEqual(result['code'], 'cancelled')
        self.assertLessEqual(len(io.sent), 1)

    def test_a_real_run_holds_the_arms_where_they_are_at_every_end(self):
        result, _, io = run(require_done=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(io.holds, 1)
        result, _, io = run(client=FakeClient(jump=1.0))
        self.assertFalse(result['isdone'])
        self.assertEqual(io.holds, 1)
        with mock.patch.object(vla_bin, 'cancel_requested', return_value=True):
            _, _, io = run(seconds=5.0)
        self.assertEqual(io.holds, 1)

    def test_the_robot_io_is_made_once_and_reused_by_the_next_run(self):
        made = []
        fake_module = mock.Mock()
        fake_module.RosIO = lambda *args, **kwargs: made.append(1) or object()
        with mock.patch.dict('sys.modules', {'aiworker_robot.skills._vla_io': fake_module}), \
                mock.patch.dict(vla_bin._SHARED, clear=True):
            first, second = vla_bin.robot_io(), vla_bin.robot_io()
        self.assertIs(first, second)
        self.assertEqual(len(made), 1)

    def test_a_dry_run_does_not_hold_the_arms(self):
        _, _, io = run(execute=False)
        self.assertEqual(io.holds, 0)

    def test_a_command_the_robot_refuses_ends_the_run_with_its_reason(self):
        io = FakeIO()
        io.send = mock.Mock(side_effect=RuntimeError('the robot does not take commands now: not armed'))
        result, _, _ = run(io=io)
        self.assertFalse(result['isdone'])
        self.assertIn('not armed', result['msg'])

    def test_seconds_must_be_a_positive_number(self):
        result, _, _ = run(seconds=-1)
        self.assertFalse(result['isdone'])

    def test_a_misspelt_parameter_is_refused(self):
        result, _, io = run(excute=False)
        self.assertFalse(result['isdone'])
        self.assertEqual(io.sent, [])


class ServerFromCard(unittest.TestCase):
    """Where the skill finds the server: the AI card `vla_bin` on a running robot, CONFIG and the environment otherwise."""

    def test_the_robot_has_the_card_on_the_sim_and_on_the_real_robot(self):
        try:
            from robot_agent.core.ai_cards import declared
        except ImportError:
            self.skipTest('needs robot_agent with AI cards')
        card = declared.declared_cards('aiworker_robot')['vla']
        self.assertEqual((card['kind'], card['aliases']), ('vlas', [vla_bin.CARD]))
        self.assertEqual(card['servers'][0]['model'], vla_bin.CONFIG['model'])
        self.assertEqual(card['servers'][0]['url'], vla_bin.CONFIG['url'])

    def test_a_bare_script_uses_config_when_the_environment_names_no_server(self):
        with mock.patch.object(vla_bin, 'runs_a_robot', return_value=False), mock.patch.dict('os.environ', clear=True):
            self.assertEqual(vla_bin.server(), (vla_bin.CONFIG['url'], vla_bin.CONFIG['model']))

    def test_a_running_robot_takes_url_and_model_from_the_card(self):
        line = {'url': 'http://10.0.0.5:11450', 'model': 'sg2-bin-6000'}
        with mock.patch.object(vla_bin, 'runs_a_robot', return_value=True), mock.patch.object(vla_bin, 'card_line', return_value=line):
            self.assertEqual(vla_bin.server(), ('http://10.0.0.5:11450', 'sg2-bin-6000'))

    def test_a_running_robot_without_the_card_fails_before_any_server_is_asked(self):
        def missing():
            raise vla_bin.SkillError("the AI card 'vla_bin' is not configured: add it in Connections -> AI")
        with mock.patch.object(vla_bin, 'runs_a_robot', return_value=True), mock.patch.object(vla_bin, 'card_line', side_effect=missing):
            result = vla_bin.vla_bin(None, seconds=1.0)
        self.assertFalse(result['isdone'])
        self.assertIn('not configured', result['msg'])


class Unconfigured(unittest.TestCase):
    def test_the_default_robot_io_refuses_while_the_cameras_are_not_set(self):
        with mock.patch.object(vla_bin, 'make_client', return_value=FakeClient()), \
                mock.patch.dict(vla_bin.CONFIG, {'cameras': None}):
            result = vla_bin.vla_bin(None, seconds=1.0)
        self.assertFalse(result['isdone'])
        self.assertIn('not configured', result['msg'])

    def test_without_ros_the_skill_says_where_to_run_it_and_sends_nothing(self):
        try:
            import rclpy  # noqa: F401
            self.skipTest('rclpy is installed here: the real feed would start')
        except ImportError:
            pass
        with mock.patch.object(vla_bin, 'make_client', return_value=FakeClient()):
            result = vla_bin.vla_bin(None, seconds=1.0)
        self.assertFalse(result['isdone'])
        self.assertIn('rclpy', result['msg'])


if __name__ == '__main__':
    unittest.main()
