"""The `vla_bin_mix` skill: `vla_bin` with two served SmolVLA policies, the one asked chosen by the phase of the task.

The absolute policy was trained on absolute joint targets; the relative one on targets relative to the state at the chunk start,
and its server turns them back into absolute joints. So both answer with absolute joints and the whole run, with every safety
check, is `vla_bin.drive`. Both models are on one vlaserve server; the phase comes from the states seen so far (`_vla_phase`).

    vla_bin_mix::bin the green bottle                            relative for the grasp and the handover
    vla_bin_mix::inputs="bin the green bottle", relative=handover     also grasp, none
    vla_bin_mix::inputs="bin the green bottle", execute=False         dry run: reads, asks, sends nothing
"""
import threading
import time

import numpy as np

from . import vla_bin
from ._common import SkillError, fail, number, skill
from ._vla_phase import PhaseTracker

ABSOLUTE_MODEL = 'sg2-smolvla-1223'  # vlaserve aliases, ~/.config/vlaserve/models.yaml
RELATIVE_MODEL = 'sg2-smolvla-rel'
RELATIVE = 'grasp,handover'
RELATIVE_PHASES = ('grasp', 'handover')  # the phases that can be asked from the relative policy


def relative_phases(value):
    """The phases asked from the relative policy: 'grasp,handover', 'handover', 'grasp' or 'none'."""
    words = [word.strip() for word in str(value or '').strip().lower().split(',')]
    if words == ['none']:
        return ()
    if not set(words) <= set(RELATIVE_PHASES):
        raise SkillError("relative must be 'grasp,handover', 'handover', 'grasp' or 'none', got %r" % (value,))
    return tuple(phase for phase in RELATIVE_PHASES if phase in words)


def _rel_speed(value):
    """How much faster the relative policy's chunks are played: 1 (default, as given) to 2."""
    speed = 1 if value is None else number(value, 'rel_speed')
    if not 1 <= speed <= 2:
        raise SkillError('rel_speed must be from 1 (off) to 2, got %r' % (value,))
    return float(speed)


def retime(actions, speed):
    """`actions` (H x D) played `speed` times as fast: the same path from the same first action, in fewer ticks."""
    actions = np.asarray(actions, dtype=float)
    if speed == 1 or len(actions) < 2:
        return actions
    last = len(actions) - 1
    at = np.minimum(np.arange(int(np.ceil(last / speed - 1e-9)) + 1) * speed, last)  # ends exactly on the last action
    return np.column_stack([np.interp(at, np.arange(len(actions)), column) for column in actions.T])


def faster_chunk(actions, speed, run=None):
    """`retime` for vlaserve's executor, which asks for the next chunk when half of the run actions (`run`, else all) are left.

    The last action is repeated so that this still happens after the same stretch of path as at speed 1; a shorter chunk alone
    would be replaced after a few actions and the arms would gain nothing."""
    run = min(run or len(actions), len(actions))
    fast = retime(actions[:run], speed)
    half = run // 2
    length = half + int(np.ceil((run - half) / speed - 1e-9))
    return np.concatenate([fast, np.repeat(fast[-1:], max(0, length - len(fast)), axis=0)])


class PhaseClient:
    """The client vlaserve's ChunkExecutor uses: one server, each chunk asked from the model of the phase of its state."""

    def __init__(self, client, absolute, relative, phases, rel_speed=1.0):
        self.client, self.phases, self.rel_speed = client, phases, rel_speed
        self.absolute, self.relative = absolute, relative
        self.models = [absolute, relative] if phases else [absolute]  # only the models this run can ask
        self.tracker = PhaseTracker()
        self.chunks = []  # (phase, model) of every chunk asked
        self.log = None  # the RunLog of the run, when there is one
        self._started = time.monotonic()

    def load(self):
        """Load every model of the run and check its shape, before anything moves."""
        for model in self.models:
            try:
                self.client.load(model=model)
                vla_bin._check_policy(self.client.spec(model), model)
            except SkillError:
                raise
            except Exception as exc:  # noqa: BLE001  (say which of the two models failed)
                raise ConnectionError('cannot load model %s: %s' % (model, exc)) from exc

    def reset(self):
        for model in self.models:
            self.client.reset(model)

    def watch(self, state):
        """A measured state: the tracker sees every tick, not only the states of the requests."""
        return self.tracker.update(state)

    def act(self, images, state=None, task=None, **rtc):
        phase = self.watch(state)
        model = self.relative if phase in self.phases else self.absolute
        if not self.chunks or self.chunks[-1] != (phase, model):
            print('vla_bin_mix: chunk %d, phase %s, model %s' % (len(self.chunks) + 1, phase, model), flush=True)
        self.chunks.append((phase, model))
        if self.log:
            self.log.chunk(time.monotonic() - self._started, len(self.chunks), phase, model)
        # an rtc prefix is in absolute joints, so it serves whichever model is asked now
        chunk = self.client.act(images=images, state=state, task=task, model=model, **rtc)
        if self.rel_speed != 1 and model == self.relative:
            chunk.actions = faster_chunk(chunk.actions, self.rel_speed, getattr(chunk, 'n_action_steps', None))
        return chunk

    def close(self):
        self.client.close()

    def summary(self):
        """One line per chunk, for end.txt."""
        speed = '\nrel_speed %g' % self.rel_speed if self.rel_speed != 1 else ''
        return speed + ''.join('\nchunk %d: %s %s' % (number, phase, model)
                               for number, (phase, model) in enumerate(list(self.chunks), 1))


class _WatchedIO:
    """The robot's io, telling the phase tracker every state read (the run reads it at each tick)."""

    def __init__(self, io, client):
        self._io, self._client = io, client

    def read_state(self):
        state = self._io.read_state()
        self._client.watch(state)
        return state

    def __getattr__(self, name):
        return getattr(self._io, name)


@skill
def vla_bin_mix(node=None, inputs=vla_bin.PROMPT, execute=True, seconds=None, stop=True, require_done=True, still=None, log=None,
                miss=False, steps=None, smooth=None, release=None, any_start=False, absolute_model=ABSOLUTE_MODEL,
                relative_model=RELATIVE_MODEL, relative=RELATIVE, to_train=False, hold_right=False, chunk_smooth=False, seam_blend=None,
                rtc=False, rtc_horizon=None, lead=None, rate=None, point=None, rel_speed=None, lag_ok=False):
    """Bin the green bottle with two served policies, one with absolute and one with relative joint actions, switched by phase.

    Everything but the three arguments below is as in `vla_bin` (same checks, limits, stops, log and end of run).
    relative='grasp,handover' (default), 'handover', 'grasp' or 'none': the phases asked from relative_model; every other chunk
    comes from absolute_model. The phases are start, grasp (left hand 10 cm from its start) until the left gripper closes, carry,
    handover (right hand 10 cm from where it waited) until the right gripper closes, after; never backwards.
    The server address is the one of the AI card `vla`; its model is not used, absolute_model and relative_model name the models.
    A run is refused before anything moves when a model it needs cannot be loaded. With log on, chunks.csv and end.txt name the
    phase and model of every chunk. Untested on the real robot.
    chunk_smooth=True and seam_blend=S (as in `vla_bin`, default off) also blend the seam where the other model takes over.
    rtc=True, rtc_horizon=N (as in `vla_bin`, default off) also guide the first chunk of the other model towards the old one.
    rel_speed=S (1 to 2, default 1 = off; try 1.3) plays the chunks of relative_model S times as fast, on the same path; not with
    rtc=True or steps=. """
    if str(inputs).strip().lower() != vla_bin.PROMPT:  # both policies were trained on this prompt only
        raise SkillError('the two policies were trained on the prompt %r only, not %r' % (vla_bin.PROMPT, inputs))
    phases = relative_phases(relative)
    speed = _rel_speed(rel_speed)
    absolute, relative_name = str(absolute_model).strip(), str(relative_model).strip()
    options = vla_bin.run_options(execute, seconds, stop, require_done, still, miss, steps, smooth, release, any_start, to_train, hold_right,
                                  chunk_smooth, seam_blend, rtc, rtc_horizon, lead, rate, point, lag_ok)
    if speed != 1 and options['rtc_horizon']:  # the RTC prefix would be at the faster pace, the model plans at its own
        raise SkillError('rel_speed cannot be used with rtc=True')
    if speed != 1 and steps is not None:  # the chunks are made longer for the whole-chunk refill point
        raise SkillError('rel_speed cannot be used with steps=')
    name = '%s + %s' % (absolute, relative_name) if phases else absolute
    client = None

    def load():
        nonlocal client
        url, _ = vla_bin.server()
        client = PhaseClient(vla_bin.make_client((url, absolute)), absolute, relative_name, phases, speed)
        client.load()
        return client, name

    return vla_bin.drive('vla_bin_mix', load, vla_bin.PROMPT, node, log, attach=lambda run_log: setattr(client, 'log', run_log),
                         policy=lambda: ('+'.join(['mix', *client.models]) if phases else absolute, client.models),
                         end_note=lambda: client.summary(), wrap_io=lambda io: _WatchedIO(io, client), **options)
