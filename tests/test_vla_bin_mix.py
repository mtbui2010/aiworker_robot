"""The `vla_bin_mix` skill: vla_bin's run, each chunk asked from the absolute or the relative policy by phase. Fake server and robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from aiworker_robot.skills import _vla_phase, vla_bin, vla_bin_mix
from test_vla_bin import CHUNK, START, FakeChunk, FakeIO, _has_vlaserve

ABSOLUTE, RELATIVE = 'sg2-smolvla-1223', 'sg2-smolvla-rel'


def moved(state, joint, by):
    out = np.array(state, dtype=np.float32)
    out[joint] += by
    return out


def demo_states():
    """One state per phase: left hand away, left closed, right hand away, right closed."""
    grasp = moved(START, 3, 0.6)  # the left elbow: the hand is well over 10 cm away
    carry = moved(grasp, 7, 0.7)  # left gripper closed
    handover = moved(carry, 11, 0.6)  # right hand well over 10 cm from where it waited
    after = moved(handover, 15, 0.7)  # right gripper closed
    return [np.array(START, np.float32), grasp, carry, handover, after]


class MixClient:
    """Stands in for one vlaserve PolicyClient that serves both models."""

    def __init__(self, missing=(), bad_shape=(), jump_from=None):
        self.missing, self.bad_shape, self.jump_from = set(missing), set(bad_shape), jump_from
        self.loaded, self.reset_models, self.asked = [], [], []

    def load(self, model=None):
        if model in self.missing:
            raise RuntimeError('HTTP 404: no model %s' % model)
        self.loaded.append(model)

    def spec(self, model=None):
        dim = 7 if model in self.bad_shape else 16
        return {'spec': {'action_dim': dim, 'state_dim': dim}}

    def reset(self, model=None):
        self.reset_models.append(model)

    def act(self, images, state=None, task=None, model=None, **_):
        self.asked.append(model)
        base = np.asarray(state, dtype=np.float32)
        actions = np.stack([base for _ in range(CHUNK)])
        if model == self.jump_from:
            actions[:, 0] += 1.0
        return FakeChunk(actions)

    def close(self):
        pass


class WalkIO(FakeIO):
    """A robot that moves through the states of the phases, at most STEP rad a joint for each read (no teleport: the jump stop)."""

    STEP = 0.05

    def __init__(self):
        super().__init__()
        self.ahead = demo_states()[1:]

    def read_state(self):
        if self.ahead:
            self.state += np.clip(self.ahead[0] - self.state, -self.STEP, self.STEP).astype(np.float32)
            if np.allclose(self.state, self.ahead[0], atol=1e-4):
                self.ahead.pop(0)
        return self.state.copy()

    def read(self):
        frames = super().read()
        frames['state'] = self.read_state()
        return frames

    def send(self, action):
        self.sent.append(np.array(action))


def run(client=None, io=None, **params):
    client, io = client or MixClient(), io or FakeIO()
    params.setdefault('seconds', 1.0)
    params.setdefault('require_done', False)
    with mock.patch.object(vla_bin, 'make_client', return_value=client), mock.patch.object(vla_bin, 'robot_io', return_value=io):
        return vla_bin_mix.vla_bin_mix(None, **params), client, io


class Tracker(unittest.TestCase):
    def test_the_phases_come_in_order(self):
        tracker = _vla_phase.PhaseTracker()
        self.assertEqual([tracker.update(s) for s in demo_states()], ['start', 'grasp', 'carry', 'handover', 'after'])

    def test_it_never_goes_back(self):
        tracker = _vla_phase.PhaseTracker()
        states = demo_states()
        for state in states[:3]:
            tracker.update(state)
        self.assertEqual(tracker.update(states[0]), 'carry')

    def test_the_right_hand_is_measured_from_where_it_was_as_the_left_gripper_closed(self):
        tracker = _vla_phase.PhaseTracker()
        start, grasp = demo_states()[:2]
        tracker.update(start)
        tracker.update(grasp)
        ready = moved(grasp, 11, 0.6)  # the right arm goes to its ready pose before the grasp
        tracker.update(ready)
        self.assertEqual(tracker.update(moved(ready, 7, 0.7)), 'carry')

    def test_a_right_hand_move_or_closing_before_the_left_grasp_changes_nothing(self):
        tracker = _vla_phase.PhaseTracker()
        tracker.update(START)
        self.assertEqual(tracker.update(moved(moved(START, 11, 0.6), 15, 0.7)), 'start')


class Relative(unittest.TestCase):
    def test_the_four_values(self):
        self.assertEqual(vla_bin_mix.relative_phases('grasp,handover'), ('grasp', 'handover'))
        self.assertEqual(vla_bin_mix.relative_phases('handover, grasp'), ('grasp', 'handover'))
        self.assertEqual(vla_bin_mix.relative_phases('handover'), ('handover',))
        self.assertEqual(vla_bin_mix.relative_phases('grasp'), ('grasp',))
        self.assertEqual(vla_bin_mix.relative_phases('none'), ())

    def test_anything_else_is_refused(self):
        for value in ('', 'carry', 'grasp,none', 'all', None):
            with self.assertRaises(vla_bin.SkillError):
                vla_bin_mix.relative_phases(value)


@unittest.skipUnless(_has_vlaserve(), 'vlaserve client not installed and no checkout next to this repo')
class Skill(unittest.TestCase):
    def asked_in_order(self, **params):
        """The models asked, repeats removed, on a run that walks through every phase."""
        result, client, _ = run(io=WalkIO(), stop=False, seconds=4.0, steps=4, any_start=True, **params)
        self.assertTrue(result['isdone'], result['msg'])
        return [m for i, m in enumerate(client.asked) if i == 0 or client.asked[i - 1] != m]

    def test_the_model_follows_the_phase(self):
        self.assertEqual(self.asked_in_order(), [ABSOLUTE, RELATIVE, ABSOLUTE, RELATIVE, ABSOLUTE])

    def test_relative_handover_only(self):
        self.assertEqual(self.asked_in_order(relative='handover'), [ABSOLUTE, RELATIVE, ABSOLUTE])

    def test_relative_none_loads_and_asks_the_absolute_model_only(self):
        result, client, _ = run(relative='none', execute=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual((client.loaded, set(client.asked)), ([ABSOLUTE], {ABSOLUTE}))

    def test_both_models_are_loaded_and_reset(self):
        result, client, _ = run(execute=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(client.loaded, [ABSOLUTE, RELATIVE])
        self.assertEqual(client.reset_models, [ABSOLUTE, RELATIVE])

    def test_other_model_names(self):
        result, client, _ = run(execute=False, absolute_model='a', relative_model='r')
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(client.loaded, ['a', 'r'])

    def test_a_missing_model_is_refused_before_anything_moves(self):
        for missing in (ABSOLUTE, RELATIVE):
            result, client, io = run(client=MixClient(missing=[missing]))
            self.assertFalse(result['isdone'])
            self.assertIn(missing, result['msg'])
            self.assertEqual((client.asked, io.sent, io.holds), ([], [], 0))

    def test_a_model_of_another_shape_is_refused(self):
        result, client, io = run(client=MixClient(bad_shape=[RELATIVE]))
        self.assertFalse(result['isdone'])
        self.assertIn(RELATIVE, result['msg'])
        self.assertEqual((client.asked, io.sent), ([], []))

    def test_the_jump_stop_applies_across_a_switch(self):
        io = WalkIO()
        result, client, _ = run(client=MixClient(jump_from=RELATIVE), io=io, stop=False, seconds=4.0, steps=4, any_start=True)
        self.assertFalse(result['isdone'])
        self.assertIn('far', result['msg'])
        self.assertIn('vla_bin_mix', result['msg'])
        self.assertEqual(client.asked[-1], RELATIVE)
        self.assertGreater(len(io.sent), 0)  # the absolute chunks before the switch ran
        self.assertEqual(io.holds, 1)

    def test_an_arm_not_at_a_start_pose_is_refused(self):
        result, client, io = run(io=FakeIO(moved(START, 3, 1.0)))
        self.assertFalse(result['isdone'])
        self.assertIn('arm_l_joint4', result['msg'])
        self.assertEqual((client.asked, io.sent), ([], []))

    def test_a_dry_run_sends_nothing(self):
        result, client, io = run(execute=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertTrue(result['dry_run'])
        self.assertEqual((io.sent, io.holds), ([], 0))
        self.assertGreaterEqual(len(client.asked), 1)

    def test_only_the_green_bottle_prompt(self):
        result, client, _ = run(inputs='bin the bottle')
        self.assertFalse(result['isdone'])
        self.assertEqual(client.asked, [])

    def test_the_run_log_and_end_txt_name_phase_and_model_of_every_chunk(self):
        with tempfile.TemporaryDirectory() as folder:
            result, client, _ = run(io=WalkIO(), stop=False, seconds=4.0, steps=4, any_start=True, log=folder)
            self.assertTrue(result['isdone'], result['msg'])
            (run_folder,) = Path(folder).iterdir()
            rows = (run_folder / 'chunks.csv').read_text().splitlines()
            end = (run_folder / 'end.txt').read_text()
        self.assertEqual(rows[0], 't_s,chunk,phase,model')
        self.assertEqual([r.split(',')[3] for r in rows[1:]], client.asked)
        for number, row in enumerate(rows[1:], 1):
            _, _, phase, model = row.split(',')
            self.assertIn('chunk %d: %s %s' % (number, phase, model), end)
        self.assertEqual(sorted({r.split(',')[2] for r in rows[1:]}), sorted(_vla_phase.NAMES))
        self.assertIn('model %s + %s' % (ABSOLUTE, RELATIVE), end)


class Register(unittest.TestCase):
    def test_it_is_a_skill_of_the_real_robot(self):
        from aiworker_robot.configs import real_pack
        self.assertEqual(real_pack.VLA_MIX_SKILL_CONFIGS, {'vla_bin_mix': ('aiworker_robot.skills.vla_bin_mix', 'vla_bin_mix')})


if __name__ == '__main__':
    unittest.main()
