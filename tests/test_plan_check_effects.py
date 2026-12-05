"""What the core's plan check (robot_agent docs/plan_check.md) can judge with this robot's declared actions."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import tempfile
import unittest

try:
    import embodiplan.action_model as ACTION_MODEL  # the sim containers have it
except ImportError:
    ACTION_MODEL = None

try:
    from robot_agent.core.pack.loader import resolve
    from robot_agent.core.planning.plan_check import CheckRobot, check_plan
    from robot_agent.core.planning.robot import RobotView
    from robot_agent.core.skill_registry import SkillRegistry
except ImportError:  # robot_agent is not on PYTHONPATH
    RobotView = None

from aiworker_robot.configs.skills_config import SKILL_CONFIGS

HELD = 'find::cube\npick::cube\n'  # two steps after which the hand holds the cube
# every action the robot declares to the core, by the skill that has it
DECLARED = {'Observe', 'Look', 'ArmJoints', 'ArmPose', 'MoveLine', 'MoveTool', 'Lift', 'LiftBy'}


@unittest.skipIf(RobotView is None, 'robot_agent is not importable')
class PlanCheckEffectsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        registry = SkillRegistry(folder.name)
        for name in SKILL_CONFIGS:
            registry.register_internal(name, 'no.such.module')  # a check never runs a skill
        self.view = RobotView.load('aiworker_robot')
        self.robot = CheckRobot(view=self.view, find_skill=registry.get)

    def check(self, plan):
        if ACTION_MODEL is None:
            self.skipTest('embodiplan is not importable')
        return check_plan(plan, self.robot)

    def test_reads_and_single_target_motions_are_judged(self):
        out = self.check('scene_info::\nlook::head_cam\narm_joints::left\narm_pose::left\nlift::home\n'
                         'dlift::-0.1\nmovel::dz=0.05\nmovet::dx=0.01')
        self.assertEqual((out['ok'], out['checked']), (True, True), out)

    def test_a_judged_motion_keeps_what_the_hand_holds(self):
        out = self.check(HELD + 'lift::home\nmovel::dz=0.05\nlook::head_cam')
        self.assertEqual((out['holding_at_end'], out['checked']), (['cube'], True), out)

    def test_no_declared_action_can_refuse_or_change_a_planned_run(self):
        # a run applies these rules too: with no pre, effects or args they do nothing there
        for name in DECLARED:
            entry = self.view.pack.entry('actions', name)
            self.assertEqual({'pre', 'effects', 'args'} & set(entry), set(), name)

    def test_what_cannot_be_judged_stays_unchecked_and_forgets_nothing(self):
        # grip lets go only when it opens; movej / moveh take comma lists the check cannot read;
        # grasp_succeed succeeds or fails on the real hand; init_arm refuses a full hand
        for step in ('grip::open', 'movej::ready', 'moveh::down,left', 'grasp_succeed::', 'init_arm::'):
            out = self.check(HELD + step)
            self.assertEqual([u['line'] for u in out['unchecked']], [3], (step, out))
            self.assertEqual((out['ok'], out['holding_at_end']), (False, ['cube']), (step, out))

    def test_only_the_declared_actions_differ_from_the_standard_pack(self):
        plain = resolve(self.view.manifest, self.view.adapter, raw=None)  # as before: no pack section
        mine = self.view.pack
        for table in set(plain.tables) | set(mine.tables):
            if table != 'actions':
                self.assertEqual(mine.table(table), plain.table(table), table)
        changed = {n for n, e in mine.table('actions').items() if plain.table('actions').get(n) != e}
        self.assertEqual(changed, DECLARED)
        for name in changed & set(plain.table('actions')):  # an overridden entry keeps its facts
            for key in ('class', 'plan_step'):
                self.assertEqual(mine.entry('actions', name)[key], plain.entry('actions', name)[key])


if __name__ == '__main__':
    unittest.main()
