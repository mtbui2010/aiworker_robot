"""The `vla_bin` skill: a pi0.5 policy served by vlaserve drives both SG2 arms to bin the bottle.

The policy was fine-tuned on `sg2_bin_v3` (40 leader-follower episodes, 15 Hz, 16-D absolute joint targets, prompt
"bin the bottle"). This skill is the client side: it reads the cameras and joints, asks the server for an action chunk
through vlaserve's own client (`PolicyClient`, `ChunkExecutor`) and sends the actions to the arms.

    vla_bin::bin the bottle                    moves the arms (execute is True by default; someone must hold the E-STOP)
    vla_bin::inputs="bin the bottle", execute=False   dry run: reads, asks the policy, sends nothing
    vla_bin::inputs="bin the bottle", seconds=20      caps the run (default CONFIG['seconds'])

Safety, in the order it acts: the prompt must be the trained one; the policy must have the 16-D shape of the data; before
a real run the arms must be near a start pose of the training episodes; every action is cut to a speed limit and a run stops
when a target is too far from the arm; the agent's Stop ends the run and every end of a real run commands the arms to hold
where they are. Commands go straight to the arm controllers' topics (see `_vla_io`), NOT through the motion service's speed cap:
the service must be armed and not stopped, values are cut to the joint limits, and the E-STOP is the last safety.
Run it where the real robot service runs (rclpy): `tools/run_vla_bin.py`.
"""
import inspect
import os
import sys
import time
from pathlib import Path

import numpy as np
from robot_body.skill.client import ServiceError

from ..guards import goal_cut
from ._common import SkillError, answer, card_model, fail, number, skill
from ._motion_client import cancel_requested
from ._vla_chunk import MAX_BLEND_S, ChunkFilter
from ._vla_done import DoneTracker, GraspCheck
from ._vla_hold import RightHold
from ._vla_io import POINT_TIME_S

PROMPT = 'bin the green bottle'  # the default: the task of sg2_bin_v5_green (the 12-18 data); the model must be trained on it
OLD_PROMPT = 'bin the bottle'  # the task of sg2_bin_v3 / v4 (aliases sg2-bin, sg2-bin-v4): still accepted when typed
PROMPTS = (PROMPT, OLD_PROMPT)
ARM_JOINTS = 7
NAMES = ['arm_l_joint%d' % i for i in range(1, 8)] + ['gripper_l_joint1'] + \
        ['arm_r_joint%d' % i for i in range(1, 8)] + ['gripper_r_joint1']  # the order of the dataset's state and action
GRIPPERS = (7, 15)  # indices of the two grippers in NAMES
# lag_ok: a target past max_jump is still followed while it got there gradually, the arm moves towards it and it is not far beyond
LAG_STEP = 0.2  # rad: a target that changed more than this in one tick is a jump
LAG_TICKS = 15  # ticks (1 s) over which the arm must have moved
LAG_MOVED = 0.1  # rad it must have moved towards the target in that time (the stops seen had 0.25)
LAG_FAR = 1.2  # rad from the arm: stopped whatever the arm does
RTC_HORIZON = 10  # actions of the old chunk the new one is guided by (LeRobot's default), 0.67 s at 15 Hz

CONFIG = {
    'url': 'http://127.0.0.1:11450',  # AIWORKER_VLASERVE_URL overrides
    'model': 'sg2-bin',  # the alias in ~/.config/vlaserve/models.yaml
    'fps': 15.0,  # the data's rate: slower than this runs the motion slower than it was shown
    'seconds': 70.0,  # cap of one run: the 40 training episodes last 29-61 s (median 39)
    'max_seconds': 120.0,
    'still_seconds': 2.0,  # the arms stand still this long after the gripper cycle: the run is done (see _vla_done)
    'smooth': 0.5,  # weight of the PREVIOUS target in the moving average of the targets sent (0 = off); 2026-12-21: jitter 0.085 -> 0.035
    'release_seconds': 1.0,  # the run ends this long after the right gripper dropped the bottle (0 = off), also while the arms still move
    'arm_speed_limit': 1.0,  # rad/s; p99 of the data is 0.55, so this is about twice the demonstrations
    'gripper_speed_limit': 3.0,  # rad/s; p99 of the data is 2.3
    'max_jump': 0.6,  # rad; a target farther than this from an arm joint stops the run
    # first frames of the 40 training episodes: min / max per joint (read 2026-12-16), the arm joints only
    'start_min': [0.720, 0.473, 0.216, -2.378, 0.289, 0.192, -0.524, 0.721, -0.705, -0.448, -2.378, -0.522, 0.192, 0.463],
    'start_max': [0.953, 0.705, 0.448, -2.153, 0.522, 0.424, -0.498, 0.953, -0.473, -0.233, -2.146, -0.290, 0.233, 0.498],
    # more start poses: the 59 episodes of 2026-12-18 (sg2_bin_v5_green) all start from one pose; state at their first sample, left then right arm
    'start_extra': [{'min': [0.312, 0.047, 0.176, -1.641, 0.197, -0.296, -0.348, 0.312, -0.047, -0.176, -1.641, -0.197, -0.296, 0.348],
                     'max': [0.312, 0.047, 0.176, -1.641, 0.197, -0.296, -0.348, 0.312, -0.047, -0.176, -1.641, -0.197, -0.296, 0.348]},
                    # the ready_back pose of configs/common/skill_configs.json (the start of the 12-23 demos), in rad
                    {'min': [0.703, 0.034, 0.280, -2.210, 0.300, -0.017, -0.357, 0.703, -0.034, -0.280, -2.210, -0.300, -0.017, 0.357],
                     'max': [0.703, 0.034, 0.280, -2.210, 0.300, -0.017, -0.357, 0.703, -0.034, -0.280, -2.210, -0.300, -0.017, 0.357]}],
    'start_margin': 0.15,  # rad, assumed (about 9 deg)
    # the robot side (read from the running robot 2026-12-16): the topics the training data was recorded from; the head is the ZED's
    # left image (meta.json of the episodes), the wrists are the RealSense colour images
    'cameras': {'head': '/zed/zed_node/left/image_rect_color/compressed',
                'wrist_l': '/camera_left/camera_left/color/image_rect_raw/compressed',
                'wrist_r': '/camera_right/camera_right/color/image_rect_raw/compressed'},
}


_SHARED = {}  # the RosIO of this process, made on the first real run


class JumpTooBig(RuntimeError):
    """A target is farther from the arm than CONFIG['max_jump']."""

    joint = None  # index in NAMES of the arm joint that was too far


class Cancelled(RuntimeError):
    """The agent's Stop was pressed."""


def check_prompt(prompt):
    """The prompt if it is a trained one (PROMPTS); anything else is refused, never guessed."""
    text = str(prompt).strip().lower()
    if text not in PROMPTS:
        raise SkillError('the policy was trained on the prompts %s only, not %r' % (' or '.join(repr(p) for p in PROMPTS), prompt))
    return text


def start_pose_problems(state):
    """[text]: every arm joint outside the range of the training start poses (plus margin); empty = near a start.

    Near ANY of the start ranges (start_min / start_max, then each of start_extra) is fine; else the problems are those of the first range."""
    state = np.asarray(state, dtype=float).reshape(-1)
    if state.size != len(NAMES):
        return ['state has %d values, expected %d' % (state.size, len(NAMES))]
    arms = np.array([i for i in range(len(NAMES)) if i not in GRIPPERS])
    margin = CONFIG['start_margin']
    ranges = [(CONFIG['start_min'], CONFIG['start_max'])] + [(r['min'], r['max']) for r in CONFIG.get('start_extra', [])]
    first = None
    for start_min, start_max in ranges:
        low, high = np.array(start_min) - margin, np.array(start_max) + margin
        problems = []
        for index, value, lo, hi in zip(arms, state[arms], low, high):
            if not lo <= value <= hi:
                problems.append('%s is %.2f rad, a start pose has %.2f to %.2f' % (NAMES[index], value, lo, hi))
        if not problems:
            return []
        first = problems if first is None else first
    return first


def limit_action(target, current, fps, last=None, lead=0.0):
    """The action to send: `target` cut to the speed limit of one tick from `current`. JumpTooBig when an arm joint is too far.

    With `lead` (rad) and the `last` command sent, an arm joint steps from that command instead, at most `lead` ahead of the arm:
    stepping from the measured joint only, an arm that trails its command moves far below the speed limit."""
    target, current = np.asarray(target, dtype=float), np.asarray(current, dtype=float)
    gap = target - current
    for index in range(len(NAMES)):
        if index not in GRIPPERS and abs(gap[index]) > CONFIG['max_jump']:
            error = JumpTooBig('target of %s is %.2f rad too far from the arm (max %.2f)' % (NAMES[index], abs(gap[index]), CONFIG['max_jump']))
            error.joint = index
            raise error
    step = np.array([CONFIG['gripper_speed_limit'] if i in GRIPPERS else CONFIG['arm_speed_limit'] for i in range(len(NAMES))]) / fps
    out = current + np.clip(gap, -step, step)
    if lead and last is not None:
        last = np.asarray(last, dtype=float)
        ahead = np.clip(last + np.clip(target - last, -step, step), current - lead, current + lead)
        arm = [index for index in range(len(NAMES)) if index not in GRIPPERS]
        out[arm] = ahead[arm]
    return out.astype(np.float32)


def vlaserve_dir():
    """The checkout of vlaserve that holds its client: AIWORKER_VLASERVE_DIR, else the sibling of this repo."""
    return Path(os.environ.get('AIWORKER_VLASERVE_DIR') or Path(__file__).resolve().parents[3] / 'vlaserve')


def vlaserve_client():
    """The module vlaserve.client (installed, or from the checkout); SkillError when neither is there."""
    try:
        import vlaserve.client as module  # noqa: PLC0415  (a robot-side install has it; the dashboard process does not need it)
        return module
    except ImportError:
        pass
    path = str(vlaserve_dir())
    if path not in sys.path:
        sys.path.append(path)
    try:
        import vlaserve.client as module  # noqa: PLC0415
    except ImportError as exc:
        raise SkillError('vlaserve client not found (pip install vlaserve, or set AIWORKER_VLASERVE_DIR): %s' % exc) from exc
    return module


CARD = 'vla_bin'  # the AI card (Connections -> AI) that names the server and the model: the common card `vla`, by its old name


def runs_a_robot():
    """True when an agent runs this skill (then the card is the only source of the server); False for a bare script or test."""
    from ._vision import _runs_a_robot  # noqa: PLC0415  (one reading of "an agent runs", shared with the detector card)
    return _runs_a_robot()


def card_lines():
    """The enabled lines {url, model, ...} of the card `vla_bin` that may serve this run: the first one for the card's own
    model (another line may hold another checkpoint), every line for a named model (the same model on each). SkillError
    when the card is missing or unusable."""
    try:
        from robot_agent.core.ai_cards import CardError, CardNotConfigured, ai  # noqa: PLC0415
    except ImportError as exc:  # an agent too old to read cards must not be answered from a hidden default
        raise SkillError('needs a robot_agent with AI cards (%s)' % exc, 'unsupported') from exc
    try:
        card = ai(CARD, kind='vlas')
        lines = [card.pool.servers[i] for i in card.pool.enabled()]
        return lines if chosen_model() else lines[:1]
    except CardNotConfigured as exc:
        raise SkillError("the AI card '%s' is not configured: add it in Connections -> AI (url of vlaserve, model)" % CARD) from exc
    except CardError as exc:  # switched off, no model, or no enabled line
        raise SkillError("the AI card '%s' cannot be used: %s" % (CARD, exc or 'no enabled line')) from exc


def chosen_model():
    """The model name this run was called with, None for the card's default (or an agent without named models)."""
    try:
        from robot_agent.core.ai_cards import choose  # noqa: PLC0415
    except ImportError:
        return None
    return choose.chosen('vla')


def card_line():
    """The first of `card_lines()`."""
    lines = card_lines()
    if not lines:
        raise SkillError("the AI card '%s' cannot be used: no enabled line" % CARD)
    return lines[0]


def _address(line):
    if not line.get('url') or not line.get('model'):
        raise SkillError("the AI card '%s' needs a url and a model" % CARD)
    return str(line['url']), str(line['model'])


def server():
    """(url, model) of the policy server: the card on a running robot; else AIWORKER_VLASERVE_URL or CONFIG (scripts, tests)."""
    if runs_a_robot():
        return _address(card_line())
    return os.environ.get('AIWORKER_VLASERVE_URL', CONFIG['url']), CONFIG['model']


def servers():
    """Every (url, model) to try before the run, in order; one run keeps the one that loaded."""
    if runs_a_robot() and chosen_model():
        return [_address(line) for line in card_lines()]
    return [server()]


def make_client(address=None):
    """The PolicyClient of the served model (a hook: tests replace it)."""
    url, model = address or server()
    return vlaserve_client().PolicyClient(url, model=model)


def load_policy():
    """(client, model) of the first server that loads the policy and serves the right shape, before anything moves."""
    candidates, errors = servers(), []
    for url, model in candidates:
        client = make_client((url, model)) if len(candidates) > 1 else make_client()
        try:
            client.load()  # no-op when the model is already loaded
            _check_policy(client.spec())
            return client, model
        except SkillError:
            raise
        except Exception as exc:  # noqa: BLE001  (a connection or a server error: the next server, the same model)
            errors.append('%s: %s' % (url, exc) if len(candidates) > 1 else str(exc))
    raise ConnectionError('; '.join(errors))


def robot_io(node=None):
    """The robot's reader and sender (a hook: tests replace it). Needs rclpy (the container of the real robot service).

    With the agent's `node` it uses the node's connections (see _vla_io), without one its own rclpy node."""
    if not CONFIG['cameras']:
        raise SkillError('robot cameras are not configured (CONFIG cameras of aiworker_robot/skills/vla_bin.py)')
    if 'io' in _SHARED:
        return _SHARED['io']  # the agent runs many times in one process: keep the camera subscriptions (no new discovery)
    try:
        from ._vla_io import RosIO  # noqa: PLC0415  (numpy and the motion client only; rclpy comes with the camera feed)
        _SHARED['io'] = RosIO(CONFIG['cameras'], NAMES, node=node)
        return _SHARED['io']
    except ImportError as exc:  # no rclpy here: a bare script or the dashboard process
        raise SkillError('vla_bin needs ROS 2 (rclpy) to read the cameras: run it where the real robot service runs (%s)' % exc) from exc


def run_log(mode, choice=None):
    """The log of this run (a hook: tests replace it) as the `log` argument asks (see _vla_log.open_log), or None."""
    from ._vla_log import LogError, open_log, parse_choice  # noqa: PLC0415
    try:
        return open_log(parse_choice(choice), mode)
    except LogError as exc:
        raise SkillError(str(exc)) from exc


def _truth(value, name):
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ('true', '1', 'yes'):
        return True
    if text in ('false', '0', 'no'):
        return False
    raise SkillError('%s must be true or false, got %r' % (name, value))


def blocked_text(blocked):
    """One line for end.txt and the agent log."""
    return 'joint %s, target %.4f, measured %.4f, chunk %d, phase %s, model %s' % (
        blocked['joint'], blocked['target'], blocked['measured'], blocked['chunk'], blocked['phase'] or '-', blocked['model'])


def _rtc_horizon(rtc, horizon):
    """None with rtc off (the default), else the horizon in actions: RTC_HORIZON or the argument, 1 to 50."""
    if not _truth(rtc, 'rtc'):
        return None
    steps = RTC_HORIZON if horizon is None else number(horizon, 'rtc_horizon')
    if steps != int(steps) or not 1 <= steps <= 50:
        raise SkillError('rtc_horizon must be a whole number from 1 to 50, got %r' % (horizon,))
    return int(steps)


def require_rtc(client, model):
    """Refuse, before anything moves, a client or a server that would run without the asked RTC."""
    if 'rtc_horizon' not in inspect.signature(vlaserve_client().ChunkExecutor.__init__).parameters:
        raise SkillError('rtc=True needs a vlaserve client with RTC: update the vlaserve checkout or package')
    models = getattr(client, 'models', None)  # vla_bin_mix: both models, asked through the one client behind it
    specs = [(name, client.client.spec(name)) for name in models] if models else [(model, client.spec())]
    missing = [name for name, info in specs if not info.get('rtc')]
    if missing:
        raise SkillError('rtc=True: the server has no RTC for %s (restart vlaserve from a version with RTC, or use rtc=False)'
                         % ', '.join(missing))


def _check_policy(info, model=None):
    spec = info.get('spec') or {}
    for key in ('action_dim', 'state_dim'):
        if spec.get(key) != len(NAMES):
            raise SkillError('the served policy has %s %r, this robot needs %d (is the server serving %r?)'
                             % (key, spec.get(key), len(NAMES), model or CONFIG['model']))


class _Run:
    """The two callbacks of ChunkExecutor, with the safety checks between the policy and the robot."""

    def __init__(self, io, execute, log=None, done=None, stop=None, grasp=None, smooth=None, hold=None, lead=0.0, rate=0.0, lag_ok=False):
        self.io, self.execute, self.log = io, execute, log
        self.points = max(1, round(rate / CONFIG['fps'])) if rate else 1  # commands sent per tick
        self.lead, self._command = lead, None  # see limit_action; _command: the last one sent
        self.lag_ok, self.waited = lag_ok, 0  # see _within_reach; waited: ticks the jump stop let pass
        self._states, self._target = [], None  # the last measured states and the last target asked
        self.hold = hold  # the RightHold of hold_right=True
        self.smooth, self._last = smooth, None  # smooth: weight of the previous target (None = off); _last: that target
        self.done, self.stop, self.done_reason = done, stop, ''  # `done` judges the actions sent; `stop` ends the loop
        self.grasp, self.missed = grasp, ''  # the missed-grasp check, only with miss=True
        self.recorder = None  # the EpisodeRecorder of a to_train run
        self.sent = 0
        self.max_gap = 0.0
        self.would_stop = None  # a dry run notes a target that a real run would have stopped on
        self.blocked = None  # the first target the jump stop refused (see _note_blocked)
        self.source = lambda: (0, None, None)  # (chunk number, phase, model) of the action being run

    def observe(self):
        if cancel_requested():
            raise Cancelled('the agent was stopped')
        observation = self.io.read()
        if self.log:
            self.log.observed(observation['images'], observation['state'])
        return observation

    def _smoothed(self, action):
        """Exponential moving average of the ARM targets (the grippers stay as asked: a late close or open would change the grasp).
        Off (None): the action passes untouched. The first action passes unchanged and starts the average."""
        if self.smooth is None:
            return action
        action = np.asarray(action, dtype=float)
        if self._last is None:
            self._last = action.copy()
            return action
        arm = [index for index in range(len(action)) if index not in GRIPPERS]
        out = action.copy()
        out[arm] = (1.0 - self.smooth) * action[arm] + self.smooth * self._last[arm]  # the policy's step-to-step noise is damped here
        self._last = out
        return out

    def _within_reach(self, action, current):
        """The target for the checks: with `lag_ok`, a joint the arm is only trailing is brought back to max_jump from it.

        The command sent is the same (it is cut far below max_jump); only the stop does not fire. A target that jumped, an arm
        that does not move towards it (blocked, or not following) and a target LAG_FAR away are left as they are, so they stop."""
        action = np.asarray(action, dtype=float)
        previous, self._target = self._target, action.copy()
        self._states = (self._states + [np.asarray(current, dtype=float).copy()])[-LAG_TICKS - 1:]
        if not self.lag_ok or previous is None or len(self._states) <= LAG_TICKS:
            return action
        gap = action - current
        moved = (current - self._states[0]) * np.sign(gap)
        lagging = (np.abs(gap) > CONFIG['max_jump']) & (np.abs(gap) <= LAG_FAR) & (np.abs(action - previous) <= LAG_STEP) \
            & (moved >= LAG_MOVED)
        lagging[list(GRIPPERS)] = False
        if not lagging.any():
            return action
        self.waited += 1
        return np.where(lagging, current + np.sign(gap) * (CONFIG['max_jump'] - 1e-3), action)

    def _note_blocked(self, error, target, current):
        """Keep and print what the jump stop refused (the first one of a run): which joint, both values, which chunk."""
        if self.blocked or error.joint is None:
            return
        number_, phase, model = self.source()
        self.blocked = {'joint': NAMES[error.joint], 'target': round(float(np.asarray(target)[error.joint]), 4),
                        'measured': round(float(np.asarray(current)[error.joint]), 4), 'chunk': number_, 'phase': phase, 'model': model}
        print('vla_bin: blocked command: ' + blocked_text(self.blocked), flush=True)

    def _send(self, safe, began):
        """Send the command of one tick; with `points` above 1, evenly spaced steps from the last command up to it.

        The steps are timed from `began` (the start of the tick), so reading and sending do not stretch the tick."""
        previous = self._command
        points = 1 if previous is None else self.points
        for index in range(1, points + 1):
            if index > 1:
                due = began + (index - 1) / (CONFIG['fps'] * points)  # the last point leaves before the next tick
                time.sleep(max(0.0, due - time.monotonic()))
                if cancel_requested():
                    raise Cancelled('the agent was stopped')
            point = safe if index == points else (previous + (safe - previous) * (index / points)).astype(np.float32)
            self.io.send(point)
            self._command = point
            if index == 1 and self.recorder:
                self.recorder.sent(safe)  # one record per tick, stamped when the tick's command starts

    def act(self, action):
        if cancel_requested():
            raise Cancelled('the agent was stopped')
        began = time.monotonic()
        action = self._smoothed(action)
        current = self.io.read_state()
        if self.hold:
            action = self.hold.apply(action, current)
        self.max_gap = max(self.max_gap, float(np.max(np.abs(np.asarray(action) - current))))
        try:
            safe = limit_action(self._within_reach(action, current), current, CONFIG['fps'], self._command, self.lead)
        except JumpTooBig as exc:
            self._note_blocked(exc, action, current)
            if self.log:
                self.log.acted(action, current, None)  # the target that stopped (or would stop) the run
            if self.execute:
                raise
            self.would_stop = self.would_stop or str(exc)
            return
        if self.execute:
            self._send(safe, began)
        if self.log:
            self.log.acted(action, current, safe if self.execute else None)
        self.sent += 1
        if self.grasp and self.execute and not self.missed:
            self.missed = self.grasp.push(safe, current)
            if self.missed:
                self.stop.set()
        if self.done and not self.done_reason:
            self.done_reason = self.done.push(safe)
            if self.done_reason:
                self.stop.set()  # the task is over: end the loop before the time limit


def _seconds(value):
    seconds = CONFIG['seconds'] if value is None else number(value, 'seconds')
    if not 0 < seconds <= CONFIG['max_seconds']:
        raise SkillError('seconds must be above 0 and at most %g, got %r' % (CONFIG['max_seconds'], value))
    return seconds


def _still(value):
    """Seconds of stillness that end a run early: the default, or the argument when it is above 0 and at most 30."""
    still = CONFIG['still_seconds'] if value is None else number(value, 'still')
    if not 0 < still <= 30:
        raise SkillError('still must be above 0 and at most 30 seconds, got %r' % (value,))
    return still


def _steps(value):
    """How many actions of each chunk are run before the next chunk replaces the rest: None (all of the chunk) or 1..100."""
    if value is None:
        return None
    steps = number(value, 'steps')
    if steps != int(steps) or not 1 <= steps <= 100:
        raise SkillError('steps must be a whole number from 1 to 100, got %r' % (value,))
    return int(steps)


def _smooth(value):
    """How much of the previously sent arm target is kept: the default CONFIG['smooth'], or 0 (off, the targets pass untouched) up to
    below 1 (larger = smoother, more lag); returns None for off."""
    weight = CONFIG['smooth'] if value is None else number(value, 'smooth')
    if not 0 <= weight < 1:
        raise SkillError('smooth must be 0 (off) or above, and below 1, got %r' % (value,))
    return None if weight == 0 else float(weight)


def _release(value):
    """Seconds between the right gripper dropping the bottle and the end of the run: the default CONFIG['release_seconds'], 0 (off) or up to 30."""
    seconds = CONFIG['release_seconds'] if value is None else number(value, 'release')
    if not 0 <= seconds <= 30:
        raise SkillError('release must be from 0 (off) to 30 seconds, got %r' % (value,))
    return float(seconds) if seconds > 0 else None


def _seam(value):
    """Seconds of the cross-fade from the old chunk to the new one: 0 (off, the default) up to MAX_BLEND_S."""
    seconds = 0 if value is None else number(value, 'seam_blend')
    if not 0 <= seconds <= MAX_BLEND_S:
        raise SkillError('seam_blend must be from 0 (off) to %g seconds, got %r' % (MAX_BLEND_S, value))
    return float(seconds)


def _lead(value):
    """How far (rad) a command may run ahead of the measured arm joint: 0 (off, the default) up to 0.4, below the jump stop."""
    lead = 0 if value is None else number(value, 'lead')
    if not 0 <= lead <= 0.4:
        raise SkillError('lead must be from 0 (off) to 0.4 rad, got %r' % (value,))
    return float(lead)


def _rate(value):
    """Commands per second sent to the arms: 0 (off, the default: one per action) or 30 to 100."""
    rate = 0 if value is None else number(value, 'rate')
    if rate != 0 and not 30 <= rate <= 100:
        raise SkillError('rate must be 0 (off) or from 30 to 100 per second, got %r' % (value,))
    return float(rate)


def _point(value):
    """Seconds the arm gets to reach each command (its time_from_start); 0 = the teleop's 0.1. Shorter: the arm follows sooner."""
    point = 0 if value is None else number(value, 'point')
    if point != 0 and not 0.07 <= point <= 0.1:
        raise SkillError('point must be 0 (off) or from 0.07 to 0.1 seconds, got %r' % (value,))
    return float(point)


def run_options(execute, seconds, stop, require_done, still, miss, steps, smooth, release, any_start, to_train=False, hold_right=False,
                chunk_smooth=False, seam_blend=None, rtc=False, rtc_horizon=None, lead=None, rate=None, point=None, lag_ok=False):
    """The checked arguments of one run, as the keyword arguments of drive() (shared with vla_bin_mix)."""
    if _truth(to_train, 'to_train') and not _truth(execute, 'execute'):
        raise SkillError('to_train=True records the commands sent: it needs execute=True')
    return {'to_train': _truth(to_train, 'to_train'), 'execute': _truth(execute, 'execute'), 'stop_early': _truth(stop, 'stop'),
            'require_done': _truth(require_done, 'require_done'), 'miss': _truth(miss, 'miss'), 'seconds': _seconds(seconds),
            'still': _still(still), 'steps': _steps(steps), 'smooth': _smooth(smooth), 'release': _release(release),
            'any_start': _truth(any_start, 'any_start'), 'hold_right': _truth(hold_right, 'hold_right'),
            'chunk_smooth': _truth(chunk_smooth, 'chunk_smooth'), 'seam_blend': _seam(seam_blend),
            'rtc_horizon': _rtc_horizon(rtc, rtc_horizon), 'lead': _lead(lead), 'rate': _rate(rate), 'point': _point(point), 'lag_ok': _truth(lag_ok, 'lag_ok')}


def drive(name, load, prompt, node, log, execute, stop_early, require_done, miss, seconds, still, steps, smooth, release,
          any_start, to_train=False, attach=None, end_note=None, wrap_io=None, policy=None, hold_right=False, chunk_smooth=False,
          seam_blend=0.0, rtc_horizon=None, lead=0.0, rate=0.0, point=0.0, lag_ok=False):
    """One run of the served policy with every safety check; `name` is the skill in the messages.

    load() returns (client, model) before anything moves. For vla_bin_mix: attach(run_log) gets the log of the run (None without
    one), end_note() returns text added to end.txt, wrap_io(io) returns the io the run uses, policy() returns (folder tag,
    model names) of a recorded episode (default: the one model)."""
    try:
        client, model = load()  # the model is named in the answer and in end.txt, never changed during the run
    except SkillError:
        raise
    except Exception as exc:  # noqa: BLE001  (a connection or a server error: the message goes to the user)
        return fail('software', '%s: the policy server did not answer: %s' % (name, exc))
    if rtc_horizon:
        require_rtc(client, model)
    io = robot_io() if node is None else robot_io(node)
    publisher = getattr(io, 'publisher', None)
    if publisher is not None:  # set on every run: the io is kept from one run to the next
        publisher.point_time_s = point or POINT_TIME_S
    if wrap_io:
        io = wrap_io(io)
    off_start = []
    if execute:
        off_start = start_pose_problems(io.read_state())
        if off_start and not any_start:
            raise SkillError('the arms are not at a start pose of the training data: ' + '; '.join(off_start)
                             + ' (any_start=True runs anyway)')
        if off_start and hold_right:  # the way to the waiting pose was only looked at from the training starts
            raise SkillError('hold_right needs a start pose of the training data: ' + '; '.join(off_start))
        if off_start:  # allowed, but never silently
            print('%s: any_start, not at a training start pose: ' % name + '; '.join(off_start), flush=True)
    client.reset()
    run_log_ = run_log('real' if execute else 'dry', log)
    if attach:
        attach(run_log_)
    import threading  # noqa: PLC0415
    cancel = threading.Event()
    run = _Run(io, execute, run_log_, DoneTracker(CONFIG['fps'], still_seconds=still, release_seconds=release) if stop_early else None, cancel,
               GraspCheck(CONFIG['fps']) if miss else None, smooth,
               RightHold(CONFIG['fps'], CONFIG['arm_speed_limit'], CONFIG['max_jump']) if hold_right else None, lead, rate, lag_ok)
    started = time.monotonic()
    asked, act, chunks = client, run.act, None
    if chunk_smooth or seam_blend:  # off: the executor gets the client and the callback untouched
        chunks = ChunkFilter(CONFIG['fps'], chunk_smooth, seam_blend, skip=GRIPPERS)
        asked, act = chunks.wrap(client), lambda row: run.act(chunks.take(row))
    filters = ('; chunk_smooth' if chunk_smooth else '') + ('; seam_blend %g' % seam_blend if seam_blend else '')
    # rtc off: the executor is built as before, so an older vlaserve client keeps working
    guided = {'rtc_horizon': rtc_horizon, 'prefix_of': chunks.planned if chunks else None} if rtc_horizon else {}
    filters += '; rtc horizon %d' % rtc_horizon if rtc_horizon else ''
    filters += '; lead %g' % lead if lead else ''
    filters += '; rate %g' % rate if rate else ''
    filters += '; point %g' % point if point else ''
    filters += '; lag_ok' if lag_ok else ''
    filters += '; cut %g' % goal_cut()  # the guard's setting, to tell runs apart
    executor = vlaserve_client().ChunkExecutor(asked, run.observe, act, fps=CONFIG['fps'], execute_steps=steps, **guided)

    def source():
        """(chunk number, phase, model) of the chunk the queued actions come from."""
        received = executor.stats.chunks
        asked_for = getattr(client, 'chunks', None)  # vla_bin_mix: (phase, model) of every chunk asked
        return (received, *asked_for[received - 1]) if asked_for and received else (received, None, model)

    run.source = source
    if to_train:
        run.recorder = _recorder(io, prompt, *(policy() if policy else (model, [model])))  # refuses before anything moves
        run.recorder.start()
    settings = {'model': model, 'steps': steps or 'all', 'smooth': smooth or 'off'}
    if chunk_smooth:
        settings['chunk_smooth'] = True
    if seam_blend:
        settings['seam_blend'] = seam_blend
    if rtc_horizon:
        settings['rtc_horizon'] = rtc_horizon
    if lead:
        settings['lead'] = lead
    if rate:
        settings['rate'] = rate
    if point:
        settings['point'] = point
    ended, result, saved = 'unknown', None, None
    try:
        try:
            stats = executor.run(task=prompt, seconds=seconds, stop=cancel)
        finally:
            if execute:
                io.hold()  # whatever ended the run (done, stop, jump, error): the arms stay where they are
    except Cancelled as exc:
        ended = 'cancelled: %s' % exc
        result = fail('cancelled', '%s stopped: %s; %d actions sent; model %s' % (name, exc, run.sent, model), sent=run.sent)
    except JumpTooBig as exc:
        ended = 'jump too big: %s' % exc
        result = fail('software', '%s stopped: %s; %d actions sent' % (name, exc, run.sent), sent=run.sent)
    except BaseException as exc:  # E-STOP, a silent camera, Ctrl-C: keep the reason, then let it go on
        ended = '%s: %s' % (type(exc).__name__, exc)
        if not run.recorder:
            raise
        saved = run.recorder.finish('failure', end_reason=ended, **settings, **_blocked_meta(run))
        print('%s: %s' % (name, saved), flush=True)
        if not (run.recorder.saving and isinstance(exc, Exception)):
            raise
        result = _error_result(name, exc, run.sent)  # answered here, so that the answer can offer the review
    else:
        ended = run.missed and 'missed grasp: ' + run.missed or run.done_reason or 'time limit (%g s)' % seconds
    finally:
        cancel.set()
        client.close()
        if run_log_:
            run_log_.end('%s; %d actions sent; model %s; steps %s; smooth %s; release %s%s%s%s%s' % (
                ended, run.sent, model, steps or 'all', smooth or 'off', release or 'off', filters,
                '; any_start: ' + '; '.join(off_start) if off_start else '', end_note() if end_note else '',
                '\nblocked: ' + blocked_text(run.blocked) if run.blocked else ''))
            run_log_.close()
    if result is None:
        result = _result(name, run, stats, ended, execute, stop_early, require_done, seconds, started, model, run_log_)
    if run.recorder:
        if saved is None:
            saved = run.recorder.finish('success' if result['isdone'] else 'failure', end_reason=ended, **settings, **_blocked_meta(run))
        result['msg'] += '; ' + saved
        if run.recorder.saving:
            from ._vla_episode import REVIEW_QUESTION, review_choices  # noqa: PLC0415
            result['choices'] = review_choices()  # the dashboard asks what to do with the episode
            result['question'] = REVIEW_QUESTION
    return result


def _blocked_meta(run):
    """The blocked command for a recorded episode's meta.json; nothing when no command was blocked."""
    return {'blocked': run.blocked} if run.blocked else {}


def _error_result(name, exc, sent):
    """The failed result of a run ended by an error, coded as the @skill wrapper codes it."""
    if isinstance(exc, SkillError):
        return fail(exc.code, '%s: %s' % (name, exc), sent=sent)
    if isinstance(exc, ServiceError):
        return fail('hw_fault', '%s: %s' % (name, exc), sent=sent)
    return fail('software', '%s: software error: %r' % (name, exc), sent=sent)


def _recorder(io, prompt, tag, models):
    """The EpisodeRecorder of a to_train run; SkillError when it cannot record."""
    from ._vla_episode import EpisodeError, EpisodeRecorder  # noqa: PLC0415
    try:
        return EpisodeRecorder(io, prompt, tag, models, CONFIG['cameras'])
    except EpisodeError as exc:
        raise SkillError(str(exc)) from exc


def _result(name, run, stats, ended, execute, stop_early, require_done, seconds, started, model, run_log_):
    """The answer of a run the executor ended by itself."""
    summary = {key: round(float(value), 1) for key, value in stats.summary().items()}
    if run.missed:
        return fail('software', '%s: missed grasp, %s; %d actions sent' % (name, run.missed, run.sent), sent=run.sent)
    seen = not stop_early or bool(run.done_reason)  # False: the limit came and the task was not seen done
    if require_done and execute and not seen:
        return fail('software', '%s: time limit reached, not confirmed done: %g s passed and the task was not seen done (no gripper close-and-open then stillness); %d actions sent'
                    % (name, seconds, run.sent), sent=run.sent)
    note = '; ' + run.done_reason if run.done_reason else '' if seen else '; the limit came and the task was not seen done'
    return answer(True, '%s %s: %d actions in %.0f s%s; model %s' % (name, 'dry run' if not execute else 'done', run.sent, time.monotonic() - started, note, model),
                  dry_run=not execute, model=model, sent=run.sent, max_gap=round(run.max_gap, 3), would_stop=run.would_stop, stats=summary,
                  log=str(run_log_.folder) if run_log_ else None)


@card_model('vla')
@skill
def vla_bin(node=None, inputs=PROMPT, execute=True, seconds=None, stop=True, require_done=True, still=None, log=None, miss=False,
            steps=None, smooth=None, release=None, any_start=False, to_train=False, hold_right=False, chunk_smooth=False,
            seam_blend=None, rtc=False, rtc_horizon=None, lead=None, rate=None, point=None, lag_ok=False):
    """Run the served policy on both arms for up to `seconds`: bins the bottle. execute=False reads and asks but sends nothing.

    `inputs` is the prompt: robot_agent passes the text after `vla_bin::` as inputs, bare or as inputs="...".
    The run ends early when a gripper closed and opened again and the arms stood still (stop=False: only at `seconds`).
    miss=True also ends it when a gripper closes past 0.95 rad without a firm hold first (off: a bottle held by its neck reads
    the same as nothing).
    A real run that only reaches `seconds` fails ("time limit reached, not confirmed done"); require_done=False reports it as a
    success. still=N: seconds the arms must stand
    still for that early end (default 2). log=True writes steps.csv and the frames of the run under $VLA_BIN_LOG_DIR or the folder
    next to the repo; log=/some/folder writes there; default: off (unless the agent has VLA_BIN_LOG_DIR).
    steps=N runs only the first N actions of every chunk (1 to 100) so the policy looks at the cameras again sooner; default: the
    whole chunk the server says to run.
    smooth=A (0 up to below 1; default 0.5, 0 = off) damps the step-to-step noise of the arm targets with a moving average: each target
    sent is (1 - A) times the new one plus A times the one sent before; the grippers are not smoothed. A larger A is smoother and lags more;
    on recorded SmolVLA runs the jitter was 0.085 without it, 0.035 with 0.5, 0.019 with 0.7 (demos 0.010).
    release=S (seconds, 0 to 30; default 1, 0 = off): the run ends S seconds after the right gripper dropped the bottle (it closed for
    half a second after the left one let go, then opened), also while the arms still move; stop=False turns every early end off.
    model='default' (the card's default model) or a name added to the AI card `vla` on the dashboard; an unknown name, or a
    model no line of the card loads, ends the skill before anything moves.
    any_start=True runs from a pose that is not a start pose of the training data (default off: such a run is refused). The policy has
    not seen such a start and may move unexpectedly; the speed limit, the jump stop and Arm still apply. end.txt names it.
    to_train=True (default off) records the run as a training episode in the demos' raw format under
    aiworker_data/vla_train/<task>_<yymmdd>_policy_<model>/, written in the background after the run has answered; the dashboard
    then offers `vla_review`, which accepts or drops it. A folder
    that cannot be written, or a silent camera, refuses the run before the robot moves.
    hold_right=True (default off) keeps the RIGHT arm at a high waiting pose until the left gripper has grasped (closed 0.5 s),
    then leads it back to the policy at the speed limit; for recordings without a low right hand. Needs a training start pose.
    Untested on the real robot.
    chunk_smooth=True (default off) filters each chunk received before it is run (Savitzky-Golay over 7 actions, no lag, arm
    joints only); seam_blend=S (seconds, 0 to 1, default 0 = off; try 0.3) cross-fades from what is left of the old chunk to
    the new one. Both act before smooth= and every safety check; both untested on the real robot.
    rtc=True (default off) is Real-Time Chunking: the server guides each new chunk towards what is left of the old one, over
    rtc_horizon=N actions (1 to 50, default 10). Needs a vlaserve server with RTC (else the run is refused); untested on the
    real robot.
    lead=R (rad, 0 to 0.4, default 0 = off; try 0.25): the speed limit steps each arm command from the one sent before, at most R
    ahead of the measured joint, so the arms reach the speed limit instead of about a fifth of it. FASTER than without, and a
    blocked arm is pushed harder; the jump stop is unchanged. Untested on the real robot.
    point=S (0.07 to 0.1, default 0 = 0.1; try 0.07): seconds the arm gets to reach each command; shorter is faster.
    lag_ok=True (default off): the jump stop does not end a run when the arm only trails a smoothly moving target and still moves\n    towards it; a jumped target, an arm that does not move, or 1.2 rad still stop it.\n    rate=HZ (30 to 100, default 0 = off; try 50) sends evenly spaced steps between two actions instead of one jump, a whole
    number per action (50 gives 45 per second), against shaking; adds about 0.05 s of lag. Untested on the real robot. """
    prompt = check_prompt(inputs)
    options = run_options(execute, seconds, stop, require_done, still, miss, steps, smooth, release, any_start, to_train, hold_right,
                          chunk_smooth, seam_blend, rtc, rtc_horizon, lead, rate, point, lag_ok)
    return drive('vla_bin', load_policy, prompt, node, log, **options)
