"""robot.yaml `behaviours:` says what the aiworker service really does with robot_body's common behaviours.

The aiworker service is its own (RealService over RealApi), so the card cannot prove command_guard or estop_latch
from robot_body's unified service: the declaration is an exception with a reason, and these tests pin the facts behind
each word. Nothing here starts a robot, a sim or a port.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def declared(variant):
    from robot_body.unified.declaration import load_declaration
    return load_declaration(ROOT / 'robot.yaml', variant, None).effective_behaviours


@needs_body
class DeclaredBehaviours(unittest.TestCase):
    def test_the_base_declares_command_guard_partial_and_estop_latch_override(self):
        for variant in ('ffw_sg2', 'ffw_bg2', 'ffw_sg2_pi05'):  # one real service: the base says it for all of them
            said = declared(variant)
            self.assertEqual((said['command_guard']['mode'], said['estop_latch']['mode']), ('partial', 'override'))
            for name in ('command_guard', 'estop_latch'):
                self.assertEqual(said[name]['source'], 'assumed', (variant, name))
                self.assertTrue(said[name]['reason'].strip(), (variant, name))
                self.assertTrue((ROOT / said[name]['ref']).is_file(), (variant, name))

    def test_shadow_stays_declared_only_for_the_sg2(self):
        self.assertEqual(declared('ffw_sg2')['shadow']['mode'], 'partial')  # the older `shadow:` read as a behaviour
        for variant in ('ffw_bg2', 'ffw_sg2_pi05'):
            self.assertNotIn('shadow', declared(variant))  # undeclared on purpose: the card says so (MANUAL)

    def test_help_switches_is_not_declared_it_is_proven_by_the_card(self):
        self.assertNotIn('help_switches', declared('ffw_sg2'))


@needs_body
class CommandGuardFacts(unittest.TestCase):
    """The words of `command_guard: partial` and the wiring that robot_body's helper can and cannot see."""

    def source(self, name):
        return (ROOT / 'aiworker_robot' / 'real' / name).read_text()

    def test_main_calls_guard_from_env_but_attaches_the_routes_through_the_service_class(self):
        from robot_body.shadow.hooks import check_service_wiring
        # the helper reads ONE module: __main__ asks for the guard, the routes are attached by shadow_hooks
        only_main = check_service_wiring(self.source('__main__.py'))
        self.assertEqual(len(only_main), 1, only_main)
        self.assertIn('attach_hooks', only_main[0])
        # the two modules together are the wiring of the SG2 service: nothing is missing
        self.assertEqual(check_service_wiring(self.source('__main__.py') + '\n' + self.source('shadow_hooks.py')), [])

    def test_build_sets_the_guard_only_with_the_shadow_address(self):
        from aiworker_robot.real import __main__ as entry
        with tempfile.TemporaryDirectory() as latch_dir:
            args = entry.parse_args(['--link', 'fake', '--profile', 'ffw_sg2', '--ros', '0', '--port', '0',
                                     '--latch-dir', latch_dir])
            for url, expected in (('', False), ('http://127.0.0.1:9', True)):
                env = {k: v for k, v in os.environ.items() if not k.startswith('ROBOT_BODY_')}
                env['ROBOT_BODY_SHADOW_URL'] = url
                with mock.patch.dict(os.environ, env, clear=True):
                    api, service = entry.build(args)
                try:
                    self.assertEqual(api.command_guard is not None, expected, url)
                finally:
                    service.close()
                    api.close()

    def test_a_joint_command_is_asked_and_a_gripper_command_is_not(self):
        from aiworker_robot.real.api import RealApi
        asked = []
        plan = mock.Mock(expected={'j': 1.0}, gripper=False)
        gripper = mock.Mock(expected={'g': 1.0}, gripper=True)
        api = mock.Mock(command_guard=lambda targets: asked.append(targets) or '')
        RealApi._ask_guard(api, plan)
        RealApi._ask_guard(api, gripper)
        self.assertEqual(asked, [[{'j': 1.0}]])  # the gripper plan never reached the guard

    def test_the_sg2_shadow_builds_its_surroundings_check_in_warn_mode_only(self):
        # guard_from_env passes RECON_MODE=block to the asking side, but Sg2ShadowHooks makes Recon in 'warn' and the
        # block path is not proven against this service: the declaration says "partial" and does not promise it
        self.assertIn("Recon(model, base, None, 'warn'", self.source('shadow_hooks.py'))


@needs_body
class EstopLatchFacts(unittest.TestCase):
    def test_realapi_has_its_own_latch_file_not_the_robotapi_one(self):
        source = (ROOT / 'aiworker_robot' / 'real' / 'api.py').read_text()
        self.assertIn('LatchFile(', source)
        self.assertNotIn('latch.keep', source)


@needs_body
class CardItem(unittest.TestCase):
    def test_the_card_item_names_the_declared_exceptions_for_the_sg2(self):
        from robot_body.card.run import check_item, open_repo
        outcome = check_item(open_repo(ROOT, 'ffw_sg2'), 'behaviours.declared')
        self.assertEqual(outcome.verdict, 'PASS', outcome.reason)
        self.assertIn('command_guard=partial', outcome.reason)
        self.assertIn('estop_latch=override', outcome.reason)

    def test_the_card_item_still_asks_for_the_shadow_of_the_bg2_and_pi05(self):
        from robot_body.card.run import check_item, open_repo
        for variant in ('ffw_bg2', 'ffw_sg2_pi05'):
            outcome = check_item(open_repo(ROOT, variant), 'behaviours.declared')
            self.assertEqual(outcome.verdict, 'MANUAL', variant)  # a warning until robot_body makes it strict
            self.assertIn('not declared and not proven: shadow', outcome.reason)
            self.assertNotIn('command_guard', outcome.reason)


if __name__ == '__main__':
    unittest.main()
