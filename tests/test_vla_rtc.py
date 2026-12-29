"""rtc=True of vla_bin / vla_bin_mix (the prefix it sends, the refusals) and the record of a blocked command."""
import inspect
import unittest
from unittest import mock

import numpy as np
from robot_body.skill.client import ServiceError  # noqa: F401  (same import path as the skill)

from aiworker_robot.skills import vla_bin, vla_bin_mix
from aiworker_robot.skills._vla_chunk import ChunkFilter
from test_vla_bin import FakeClient, _has_vlaserve, run


def _client_has_rtc():
    if not _has_vlaserve():
        return False
    return 'rtc_horizon' in inspect.signature(vla_bin.vlaserve_client().ChunkExecutor.__init__).parameters


class RtcClient(FakeClient):
    """A server with RTC: says so in its spec and keeps every prefix it is asked with."""

    def __init__(self, has_rtc=True, **kwargs):
        super().__init__(**kwargs)
        self.has_rtc, self.prefixes = has_rtc, []

    def spec(self, *args):
        return {**super().spec(*args), 'rtc': self.has_rtc}

    def act(self, *args, rtc=None, **kwargs):
        self.prefixes.append(rtc)
        return super().act(*args, **kwargs)


class Planned(unittest.TestCase):
    def test_the_prefix_is_the_filtered_and_blended_plan_without_the_tag_columns(self):
        chunks = ChunkFilter(15.0, blend_s=0.2, skip=())
        first = chunks.add(np.zeros((10, 2)))
        chunks.take(first[0])
        second = chunks.add(np.ones((10, 2)))
        np.testing.assert_allclose(chunks.planned(second[1:4]), np.ones((3, 2)))  # not taken from yet: not blended
        chunks.take(second[1])
        planned = chunks.planned(second[2:5])
        self.assertEqual(planned.shape, (3, 2))
        self.assertTrue(np.all((planned > 0) & (planned <= 1)) and planned[0, 0] < 1)  # still blending from the old one


@unittest.skipUnless(_client_has_rtc(), 'no vlaserve client with RTC (AIWORKER_VLASERVE_DIR)')
class Rtc(unittest.TestCase):
    def test_off_by_default_nothing_extra_is_sent(self):
        result, client, io = run(client=RtcClient(), seconds=2.5, require_done=False)
        self.assertGreater(len(io.sent), 0, result)
        self.assertTrue(client.prefixes)
        self.assertEqual([p for p in client.prefixes if p], [])

    def test_on_sends_the_rest_of_the_old_chunk_in_sixteen_joints(self):
        for extra in ({}, {'chunk_smooth': True, 'seam_blend': 0.3}):
            result, client, io = run(client=RtcClient(), seconds=2.5, require_done=False, rtc=True, **extra)
            self.assertGreater(len(io.sent), 0, result)
            sent = [p for p in client.prefixes if p]
            self.assertTrue(sent, result)
            self.assertEqual((sent[0]['horizon'], sent[0]['prefix'].shape[1]), (10, 16))

    def test_the_horizon_argument(self):
        _, client, _ = run(client=RtcClient(), seconds=2.5, require_done=False, rtc=True, rtc_horizon=4)
        self.assertEqual({p['horizon'] for p in client.prefixes if p}, {4})
        for bad in (0, 51, 2.5):
            result, _, io = run(client=RtcClient(), rtc=True, rtc_horizon=bad)
            self.assertIn('rtc_horizon', str(result))
            self.assertEqual(io.sent, [])

    def test_a_server_without_rtc_is_refused_before_anything_moves(self):
        result, client, io = run(client=RtcClient(has_rtc=False), rtc=True)
        self.assertIn('no RTC', str(result))
        self.assertEqual((io.sent, client.prefixes), ([], []))

    def test_both_models_of_the_mix_are_asked_about_rtc(self):
        one = mock.Mock()
        one.spec.side_effect = lambda model: {'rtc': model == 'a'}
        client = vla_bin_mix.PhaseClient(one, 'a', 'b', ('grasp',))
        with self.assertRaisesRegex(Exception, 'no RTC for b '):
            vla_bin.require_rtc(client, 'a + b')

    def test_the_mix_passes_the_same_prefix_to_the_model_it_asks(self):
        one = mock.Mock()
        client = vla_bin_mix.PhaseClient(one, 'a', 'b', ())
        client.act(images={}, state=np.zeros(16), task='t', rtc={'delay': 1})
        self.assertEqual(one.act.call_args.kwargs['rtc'], {'delay': 1})
        client.act(images={}, state=np.zeros(16), task='t')
        self.assertNotIn('rtc', one.act.call_args.kwargs)


@unittest.skipUnless(_has_vlaserve(), 'vlaserve client not installed and no checkout next to this repo')
class Blocked(unittest.TestCase):
    def blocked_run(self, **kwargs):
        ends = []
        log = mock.Mock(folder='x')
        log.end.side_effect = ends.append
        with mock.patch.object(vla_bin, 'run_log', return_value=log):
            result, _, io = run(client=FakeClient(jump=1.0), seconds=1.0, log=True, **kwargs)
        return result, io, ends

    def test_end_txt_names_the_refused_command(self):
        result, io, ends = self.blocked_run()
        self.assertIn('too far from the arm', str(result))
        self.assertEqual(io.sent, [])
        line = ends[0].split('\nblocked: ')[1]
        for word in ('joint arm_', 'target ', 'measured ', 'chunk 1,', 'phase -,', 'model '):
            self.assertIn(word, line)

    def test_the_values_are_those_of_the_joint_that_stopped(self):
        state = np.zeros(16)
        target = np.zeros(16)
        target[9] = 0.9
        rows = vla_bin._Run(None, True)
        rows.source = lambda: (3, 'grasp', 'm')
        try:
            vla_bin.limit_action(target, state, 15.0)
        except vla_bin.JumpTooBig as error:
            rows._note_blocked(error, target, state)
        self.assertEqual(rows.blocked, {'joint': 'arm_r_joint2', 'target': 0.9, 'measured': 0.0, 'chunk': 3,
                                        'phase': 'grasp', 'model': 'm'})

    def test_a_run_that_is_not_blocked_writes_no_such_line(self):
        ends = []
        log = mock.Mock(folder='x')
        log.end.side_effect = ends.append
        with mock.patch.object(vla_bin, 'run_log', return_value=log):
            run(seconds=0.5, require_done=False, log=True)
        self.assertNotIn('blocked', ends[0])


if __name__ == '__main__':
    unittest.main()
