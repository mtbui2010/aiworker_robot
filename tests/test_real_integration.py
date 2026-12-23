"""The three real-robot streams together: one environment switch, the SG2 profile and the SG2 kinematics in the service.

Everything here runs on a FakeLink (`--link fake`): nothing can reach a robot.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from body_needed import body_folder  # noqa: E402
from real_fixture import RealServiceTest  # noqa: E402

from aiworker_robot import site  # noqa: E402
from aiworker_robot.configs import real_pack, skills_config  # noqa: E402
from aiworker_robot.real.__main__ import build, parse_args  # noqa: E402
from aiworker_robot.skills._motion_client import MotionClient  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
KINEMATICS = 'aiworker_robot.real.sg2_kinematics:build'  # what run_real.sh passes to --kinematics
try:
    import mujoco  # noqa: F401
    HAVE_ENGINE = True
except ImportError:  # the system python has no mujoco
    HAVE_ENGINE = False


def get(url, path):
    """Decoded JSON of one GET."""
    with urllib.request.urlopen(url + path, timeout=10) as reply:
        return json.loads(reply.read())


class RealServiceFromProfile(unittest.TestCase):
    """The service started the way run_real.sh starts it: `--link fake --profile ffw_sg2` (and a kinematics factory)."""

    extra = ()  # more command line words a test class adds

    def setUp(self):
        latch = tempfile.mkdtemp(prefix='real_latch_')
        args = parse_args(['--port', '0', '--link', 'fake', '--profile', 'ffw_sg2', '--latch-dir', latch, *self.extra])
        self.api, self.service = build(args)
        self.service.start()
        self.addCleanup(self.api.close)
        self.addCleanup(self.service.close)
        self.url = 'http://127.0.0.1:%d' % self.service.port
        old = os.environ.get('AIWORKER_SCENE_URL')
        os.environ['AIWORKER_SCENE_URL'] = self.url  # the skills find the service here
        self.addCleanup(lambda: os.environ.pop('AIWORKER_SCENE_URL', None) if old is None
                        else os.environ.__setitem__('AIWORKER_SCENE_URL', old))
        self.link = self.api.link


class OneSwitch(unittest.TestCase):
    """AIWORKER_REAL_ROBOT=1 is the only switch of the real robot: the skills, the manifest and the buttons follow it."""

    def test_the_skills_and_the_buttons_read_the_same_variable(self):
        self.assertEqual(real_pack.REAL_ENV, 'AIWORKER_REAL_ROBOT')
        self.assertEqual(site.REAL_ROBOT_VARIABLE, real_pack.REAL_ENV)

    def test_the_four_skills_and_the_real_buttons_switch_on_together(self):
        for value in ('1', 'true', 'yes'):
            env = {real_pack.REAL_ENV: value}
            self.assertTrue(real_pack.real_mode(env), value)
            self.assertTrue(site.is_real_robot(env), value)
        for env in ({}, {'AIWORKER_REAL': '1'}, {real_pack.REAL_ENV: '0'}, {'AIWORKER_PROFILE': 'ffw_sg2'}):
            self.assertFalse(real_pack.real_mode(env), env)
            self.assertFalse(site.is_real_robot(env), env)

    def test_the_skill_table_follows_the_switch(self):
        old = os.environ.get(real_pack.REAL_ENV)
        self.addCleanup(lambda: os.environ.pop(real_pack.REAL_ENV, None) if old is None
                        else os.environ.__setitem__(real_pack.REAL_ENV, old))
        os.environ[real_pack.REAL_ENV] = '1'
        import importlib  # noqa: PLC0415
        table = importlib.reload(skills_config).SKILL_CONFIGS
        os.environ.pop(real_pack.REAL_ENV, None)
        importlib.reload(skills_config)
        self.assertTrue({'robot_arm', 'robot_disarm', 'robot_stop', 'robot_safety'} <= set(table))

    def test_no_file_of_the_repo_names_the_old_switch(self):
        old = re.compile(r'AIWORKER_REAL(?![A-Z_])')  # AIWORKER_REAL alone, not AIWORKER_REAL_ROBOT
        found = []
        for path in list(ROOT.glob('aiworker_robot/**/*')) + list(ROOT.glob('docs/*.md')) + list(ROOT.glob('sim/scripts/*.sh')) \
                + [ROOT / 'README.md']:  # CHANGELOG.md is history: it may name the old switch
            if path.is_file() and path.suffix in ('.py', '.md', '.sh', '.yaml', '.json') and old.search(path.read_text()):
                found.append(str(path.relative_to(ROOT)))
        self.assertEqual(found, [])

    def test_run_real_sets_the_switch_the_profile_and_the_kinematics_for_the_service(self):
        text = (ROOT / 'sim' / 'scripts' / 'run_real.sh').read_text()
        self.assertIn('AIWORKER_REAL_ROBOT=1', text)
        self.assertIn('export AIWORKER_PROFILE=$PROFILE', text)
        joined = text.replace('\\\n', ' ')  # a line ending in a backslash goes on
        service_line = next(line for line in joined.splitlines() if '-m aiworker_robot.real' in line and '"$SERVICE_PY"' in line)
        self.assertIn('--profile "$PROFILE"', service_line)
        self.assertIn('--kinematics ' + KINEMATICS, service_line)


class ButtonsNameExistingSkills(unittest.TestCase):
    """The real robot's dashboard must not offer a button whose skill is not there."""

    def test_every_skill_of_buttons_real_exists_in_real_mode(self):
        old = os.environ.get(real_pack.REAL_ENV)
        self.addCleanup(lambda: os.environ.pop(real_pack.REAL_ENV, None) if old is None
                        else os.environ.__setitem__(real_pack.REAL_ENV, old))
        os.environ[real_pack.REAL_ENV] = '1'
        import importlib  # noqa: PLC0415
        table = set(importlib.reload(skills_config).SKILL_CONFIGS)
        os.environ.pop(real_pack.REAL_ENV, None)
        importlib.reload(skills_config)
        buttons = json.loads((ROOT / 'aiworker_robot' / 'configs' / 'common' / 'buttons.json').read_text())
        used = set()
        for button in buttons:
            for line in button['plan'].splitlines():  # a plan is skill::arguments, one per line
                used.add(line.split('::', 1)[0].strip())
        self.assertEqual(sorted(used - table), [])
        self.assertTrue({'robot_arm', 'robot_disarm', 'robot_stop', 'robot_safety'} <= used)

    def test_the_names_are_declared_in_the_real_manifest_too(self):
        declared = {skill['name'] for skill in real_pack.manifest_data({real_pack.REAL_ENV: '1'})['skills']}
        buttons = json.loads((ROOT / 'aiworker_robot' / 'configs' / 'common' / 'buttons.json').read_text())
        used = {line.split('::', 1)[0].strip() for button in buttons for line in button['plan'].splitlines()}
        self.assertEqual(sorted(used - declared), sorted(real_pack.OPERATOR_SKILL_CONFIGS))  # only the Arm button's skill


class ProfileLimitsInTheService(RealServiceFromProfile):
    """Limits, steps and speed come from profile/ffw_sg2.yaml, not from a BG2 based fixture."""

    def test_the_service_starts_on_the_sg2_profile(self):
        self.assertEqual(self.api.profile.name, 'ffw_sg2')
        self.assertEqual(get(self.url, '/capabilities')['robot'], 'ffw_sg2')

    def test_the_wrist_and_shoulder_limits_are_the_sg2_ones(self):
        profile = self.api.profile
        self.assertEqual(profile.limits('arm_l_joint7'), (-1.5804, 1.8201))
        self.assertEqual(profile.limits('arm_r_joint7'), (-1.8201, 1.5804))
        self.assertEqual(profile.limits('arm_r_joint2'), (-3.14, 0.0))
        self.assertEqual(profile.limits('lift_joint'), (-0.5, 0.0))

    def test_a_target_past_an_sg2_limit_is_refused_and_nothing_is_sent(self):
        self.api.arm()
        self.link.positions['arm_r_joint2'] = -0.05
        result = MotionClient().move_joints({'arm_r_joint2': 0.05})  # the BG2 allows it, the SG2 does not
        self.assertEqual((result['success'], result['status']), (False, 'rejected'), result)
        self.assertEqual(self.link.sent, [])

    def test_the_lift_step_is_the_profile_step(self):
        self.api.arm()
        self.link.positions['lift_joint'] = -0.25
        MotionClient().move_joints({'lift_joint': -0.4})
        self.assertAlmostEqual(self.link.sent[-1].points[-1].positions['lift_joint'], -0.27)

    def test_a_joint_step_is_the_profile_step(self):
        self.api.arm()
        MotionClient().move_joints({'arm_l_joint1': 1.0})
        self.assertAlmostEqual(self.link.sent[-1].points[-1].positions['arm_l_joint1'], 0.1)

    def test_the_profile_speed_is_read_for_the_duration(self):
        self.assertEqual(self.api.profile.joints['arm_l_joint1'].max_velocity, 0.5)
        self.assertEqual(self.api.profile.joints['lift_joint'].max_velocity, 0.05)

    def test_the_gripper_is_driven_with_the_urdf_limit_angles_the_profile_assumes(self):
        self.api.arm()
        self.assertEqual(sorted(self.api.profile.grippers), ['left', 'right'])
        mapping = self.api.profile.grippers['left']
        self.assertEqual((mapping.at_open_rad, mapping.at_closed_rad), (0.0, 1.1))  # the URDF limits, not measured
        self.link.positions['gripper_l_joint1'] = mapping.angle_of(0.05)
        result = MotionClient().move_gripper('left', 0.051)
        self.assertTrue(result['success'], result)
        self.assertEqual(self.link.sent[-1].joints[-1], 'gripper_l_joint1')  # the finger joint is commanded
        self.assertEqual(get(self.url, '/capabilities')['provides']['gripper'], ['move'])  # offered now (was [])


class ProfileStepRead(unittest.TestCase):
    """A step cap written in the profile wins over a larger one of the command line."""

    def test_the_smaller_of_the_profile_step_and_the_configured_step_is_used(self):
        from aiworker_robot.real.safety import SafetyConfig, step_limit  # noqa: PLC0415
        config = SafetyConfig()
        self.assertEqual(step_limit(config, 'revolute', None), config.step_rad)
        self.assertEqual(step_limit(config, 'revolute', 0.05), 0.05)
        self.assertEqual(step_limit(config, 'revolute', 0.5), config.step_rad)
        self.assertEqual(step_limit(config, 'prismatic', 0.01), 0.01)


class Sg2KinematicsInTheService(RealServiceFromProfile):
    """--kinematics aiworker_robot.real.sg2_kinematics:build: GET /tool_pose and movel / movet on the SG2."""

    extra = ('--kinematics', KINEMATICS)

    def test_the_tool_pose_at_zero_is_the_hand_computed_one_of_the_urdf_tests(self):
        for arm, y in (('left', 0.2275), ('right', -0.2275)):
            body = get(self.url, '/tool_pose?arm=' + arm)
            for got, want in zip(body['position'], (-0.0199, y, 0.5751)):
                self.assertAlmostEqual(got, want, places=6)
            self.assertEqual(body['quaternion'], [0.0, 0.0, 0.0, 1.0])

    def test_the_tool_pose_follows_the_measured_lift(self):
        self.link.positions['lift_joint'] = -0.3
        self.assertAlmostEqual(get(self.url, '/tool_pose?arm=left')['position'][2], 0.2751, places=6)

    def test_movel_is_offered(self):
        self.assertIn('move_linear', get(self.url, '/capabilities')['provides']['joints'])
        self.assertNotIn('joints/move_linear', get(self.url, '/health')['unsupported'])

    @unittest.skipUnless(HAVE_ENGINE and body_folder() is not None,
                         'the straight line needs mujoco and robot_body (python of env sim)')
    def test_a_short_line_up_is_planned_and_clipped_to_the_step(self):
        self.api.arm()
        self.link.positions.update({'arm_l_joint2': 0.3, 'arm_l_joint4': -1.2, 'arm_l_joint6': 0.5})
        pose = get(self.url, '/tool_pose?arm=left')
        before = pose['position']
        target = [before[0], before[1], before[2] + 0.02]
        result = MotionClient().move_cartesian('left', target, pose['quaternion'])  # same orientation, 2 cm up
        self.assertTrue(self.link.sent, result)
        self.assertEqual({goal.controller for goal in self.link.sent}, {'arm_l_controller'})

    @unittest.skipUnless(HAVE_ENGINE and body_folder() is not None,
                         'the straight line needs mujoco and robot_body (python of env sim)')
    def test_the_skills_movel_and_movet_send_a_goal_to_the_left_arm(self):
        from aiworker_robot.skills import arm  # noqa: PLC0415
        self.api.arm()
        self.link.positions.update({'arm_l_joint2': 0.3, 'arm_l_joint4': -1.2, 'arm_l_joint6': 0.5})
        for skill_name in ('movel', 'movet'):
            sent = len(self.link.sent)
            reply = getattr(arm, skill_name)(arm='left', dz=0.01)
            self.assertGreater(len(self.link.sent), sent, (skill_name, reply))


class WithoutKinematicsFactory(RealServiceFromProfile):
    """The default of the command line is unchanged: no factory, no tool pose."""

    def test_the_tool_pose_is_not_provided(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            get(self.url, '/tool_pose?arm=left')
        self.assertEqual(caught.exception.code, 501)


class LatchFolder(unittest.TestCase):
    """The e-stop latch lives in the folder run_real.sh names (the container's writable one), never beside the code."""

    def test_run_real_passes_its_output_folder_as_the_latch_folder(self):
        text = (ROOT / 'sim' / 'scripts' / 'run_real.sh').read_text().replace('\\\n', ' ')
        service_line = next(line for line in text.splitlines() if '-m aiworker_robot.real' in line and '"$SERVICE_PY"' in line)
        self.assertIn('--latch-dir "$OUT"', service_line)

    def test_the_latch_file_is_written_in_the_given_folder(self):
        latch = Path(tempfile.mkdtemp(prefix='real_latch_given_'))
        api, service = build(parse_args(['--port', '0', '--link', 'fake', '--profile', 'ffw_sg2', '--latch-dir', str(latch)]))
        self.addCleanup(service.close)
        self.addCleanup(api.close)
        api.estop()
        self.assertEqual([path.name.split('.')[0] for path in latch.iterdir()], ['estop_latched'])


class OperatorArm(unittest.TestCase):
    """Arming is an operator action: no planner-visible skill, only the dashboard button and the service route."""

    def test_the_real_manifest_does_not_list_robot_arm(self):
        data = real_pack.manifest_data({real_pack.REAL_ENV: '1'})
        self.assertNotIn('robot_arm', {skill['name'] for skill in data['skills']})
        self.assertNotIn('RobotArm', data['pack']['actions'])
        self.assertNotIn('robot_arm', real_pack.REAL_SKILL_CONFIGS)
        self.assertTrue({'robot_disarm', 'robot_stop', 'robot_safety'} <= set(real_pack.REAL_SKILL_CONFIGS))

    def test_the_dashboard_button_arms_through_the_operator_skill_only(self):
        from aiworker_robot.skills import robot_safety  # noqa: PLC0415
        self.assertEqual(real_pack.OPERATOR_SKILL_CONFIGS, {'robot_arm': ('aiworker_robot.skills.robot_safety', 'robot_arm')})
        plans = {button['id']: button['plan'] for button in json.loads(
            (ROOT / 'aiworker_robot' / 'configs' / 'common' / 'buttons.json').read_text())}
        self.assertEqual(plans['safety_arm'], 'robot_arm::by="%s"' % robot_safety.OPERATOR)

    def test_the_operator_skill_is_in_the_registry_table_in_real_mode_only(self):
        import importlib  # noqa: PLC0415
        old = os.environ.get(real_pack.REAL_ENV)
        self.addCleanup(lambda: os.environ.pop(real_pack.REAL_ENV, None) if old is None
                        else os.environ.__setitem__(real_pack.REAL_ENV, old))
        os.environ[real_pack.REAL_ENV] = '1'
        real = set(importlib.reload(skills_config).SKILL_CONFIGS)
        os.environ.pop(real_pack.REAL_ENV, None)
        sim = set(importlib.reload(skills_config).SKILL_CONFIGS)
        self.assertIn('robot_arm', real)
        self.assertNotIn('robot_arm', sim)


class OperatorArmOnTheService(RealServiceFromProfile):
    """The operator skill and the service route against a FakeLink service."""

    def test_the_skill_refuses_without_the_operator_word_and_arms_with_it(self):
        from aiworker_robot.skills import robot_safety  # noqa: PLC0415
        refused = robot_safety.robot_arm()
        self.assertFalse(refused['isdone'], refused)
        self.assertFalse(self.api.safety()['armed'])
        armed = robot_safety.robot_arm(by=robot_safety.OPERATOR)
        self.assertTrue(armed['isdone'], armed)
        self.assertTrue(self.api.safety()['armed'])

    def test_the_service_route_still_arms(self):
        request = urllib.request.Request(self.url + '/arm', data=b'{}', headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=10) as reply:
            self.assertTrue(json.loads(reply.read())['success'])
        self.assertTrue(self.api.safety()['armed'])


class ControllersBelongToTheirProfile(unittest.TestCase):
    """controllers.yaml is the SG2's: a profile of another robot must not run against it (REAL_PROFILE=ffw_bg2)."""

    def test_the_bg2_profile_is_refused(self):
        from aiworker_robot.real.profile import RealProfileError, load_real_profile  # noqa: PLC0415
        with self.assertRaises(RealProfileError) as caught:
            load_real_profile('ffw_bg2')
        self.assertIn('ffw_sg2', str(caught.exception))  # says which robot the controllers belong to

    def test_the_service_does_not_start_on_the_bg2_profile(self):
        from aiworker_robot.real.profile import RealProfileError  # noqa: PLC0415
        args = parse_args(['--port', '0', '--link', 'fake', '--profile', 'ffw_bg2', '--latch-dir', tempfile.mkdtemp()])
        with self.assertRaises(RealProfileError):
            build(args)

    def test_the_sg2_profile_loads(self):
        from aiworker_robot.real.profile import load_real_profile  # noqa: PLC0415
        self.assertEqual(load_real_profile('ffw_sg2').name, 'ffw_sg2')


class GripperStepClip(RealServiceTest):
    """A profile with a gripper map (the fixture's) clips a finger step like any other joint."""

    def setUp(self):
        super().setUp()
        self.api.arm()
        self.mapping = self.profile.grippers['left']

    def test_a_big_opening_change_is_cut_to_the_step_and_not_called_a_success(self):
        self.link.positions['gripper_l_joint1'] = self.mapping.at_closed_rad  # closed: the opening is at its smallest
        reply = MotionClient().move_gripper('left', self.mapping.max_width)  # fully open in one command
        sent = self.link.sent[-1].points[-1].positions['gripper_l_joint1']
        self.assertAlmostEqual(abs(sent - self.mapping.at_closed_rad), 0.1, places=6)  # the step limit, rad
        self.assertFalse(reply['success'], reply)
        self.assertIn('step limited', reply['message'])

    def test_a_small_change_inside_the_step_is_a_plain_success(self):
        self.link.positions['gripper_l_joint1'] = self.mapping.angle_of(0.05)
        reply = MotionClient().move_gripper('left', 0.05 + 0.001)
        self.assertTrue(reply['success'], reply)

    def test_the_clip_keeps_the_direction_so_repeating_gets_there(self):
        self.link.positions['gripper_l_joint1'] = self.mapping.at_closed_rad
        client = MotionClient()
        for _ in range(30):  # 1.1 rad of travel in steps of 0.1 rad
            reply = client.move_gripper('left', self.mapping.max_width)
            if reply['success']:
                break
        self.assertTrue(reply['success'], reply)
        self.assertAlmostEqual(self.link.positions['gripper_l_joint1'], self.mapping.at_open_rad, places=3)


if __name__ == '__main__':
    unittest.main()
