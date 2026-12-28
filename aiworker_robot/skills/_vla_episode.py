"""Training episodes recorded from a policy run (`vla_bin` / `vla_bin_mix` with to_train=True), in the demos' raw format.

The files are written by robot_teleop's own `recorder_core.EpisodeWriter` (the demos' recorder), found next to this repo. While the
run goes a thread samples the cameras and joints and feeds the writer, which stages the frames on the local disk; the run hands over
every command it sends. After the run the writer makes streams.npz and meta.json and moves the episode into the dataset folder.

A command is stored as it was in force: at its send time and again just before the next one. The converter interpolates the action stream
linearly, so with this every converted action is exactly one sent command. The values are follower targets, so the leader offsets are 0.

Writing and copying the episode takes about half a minute (sshfs), so `finish` does it in a thread and the run answers at once.
Until it is written the data folder names no last episode, so `review` cannot act on an older one.

A successful run is accepted as it is saved (DONE, review `auto`); a failed or stopped one has no DONE. `review` (skill `vla_review`)
accepts an episode, or moves it to trash/.
"""
import importlib
import inspect
import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

from robot_body import data_dirs

from ._vla_io import JOINT_LIMITS, SIDE_JOINTS

SAMPLE_HZ = 15.0
HOLD_GAP_S = 1e-4  # how long before the next command the previous one is repeated
ROBOT = 'ffw_sg2'
BODY_JOINTS = ['lift_joint', 'head_joint1', 'head_joint2']
JOINT_NAMES = SIDE_JOINTS['left'] + SIDE_JOINTS['right']  # the 16 columns of the state
GRIPPERS = ['gripper_l_joint1', 'gripper_r_joint1']
ACTION_STREAMS = {'action_leader_l': ('left', ''), 'action_leader_r': ('right', ''),
                  'raw_leader_l': ('left', 'raw_'), 'raw_leader_r': ('right', 'raw_')}  # declared as in the demos' meta.json
COMMAND_TOPIC = '/leader/joint_trajectory_command_broadcaster_%s/%sjoint_trajectory'
CAMERA_SIZE = {'head': '1280x720', 'wrist_l': '640x480', 'wrist_r': '640x480'}  # the export hints of the demos' meta.json
CAMERA_ROTATE = {'wrist_l': '270', 'wrist_r': '270'}
STAGE_DIR = 'vla_episode_stage'  # under the local temporary folder: the frames of the running episode
LAST_FILE = '.last_policy_episode'  # in the data folder: the episode `review` acts on
USES = ('good', 'correction', 'drop')
# what the dashboard offers when a run has recorded an episode: the same plans as the `vla_review` panel buttons
REVIEW_CHOICES = tuple({'label': label, 'plan': 'vla_review::use="%s"' % use} for label, use in (('Yes', 'good'), ('No', 'drop')))
REVIEW_QUESTION = 'Use this run as training data?'
NAME_MAX = 60  # a dataset name of the Data tab: A-Z a-z 0-9 _ - only, at most this long
_saving = {}  # data folder -> (thread, choice box) of its newest save in this process
_failed = {}  # data folder -> why its newest save failed
_lock = threading.Lock()  # guards a choice box: {'use': choice made while saving, 'closed': no more taken}


class EpisodeError(RuntimeError):
    """The episode cannot be recorded or reviewed."""


def review_choices():
    """REVIEW_CHOICES as the plain list a skill result carries."""
    return [dict(choice) for choice in REVIEW_CHOICES]


def root_dir():
    """<parent of the repo>/aiworker_data/vla_train (ROBOT_DATA_DIR moves it): the folder the demos are recorded in."""
    return data_dirs.vla_train(Path(__file__).resolve().parents[2], 'aiworker')


def teleop_dir():
    """The checkout of robot_teleop: AIWORKER_ROBOT_TELEOP_DIR, else the sibling of this repo."""
    return Path(os.environ.get('AIWORKER_ROBOT_TELEOP_DIR') or Path(__file__).resolve().parents[3] / 'robot_teleop')


def teleop_module(name):
    """robot_teleop.<name> (installed, or from the checkout); EpisodeError when neither is there."""
    path = str(teleop_dir())
    if path not in sys.path and (Path(path) / 'robot_teleop').is_dir():
        sys.path.append(path)
    try:
        return importlib.import_module('robot_teleop.' + name)
    except ImportError as exc:
        raise EpisodeError('robot_teleop not found (put it next to this repo, or set AIWORKER_ROBOT_TELEOP_DIR): %s' % exc) from exc


def _safe(text):
    """`text` as one part of a dataset name."""
    return re.sub(r'[^A-Za-z0-9_-]+', '-', str(text)).strip('-_') or 'unnamed'


def task_folder(prompt, policy, when):
    """<task>_<yymmdd>_policy_<model>, e.g. bin_green_bottle_261223_policy_mix_smolvla-1223_smolvla-rel.

    `policy` is a model name, or several names joined by '+'. The name always passes the Data tab's rule (NAME_MAX): the robot prefix
    of a model is left out and a long task is cut. meta.json keeps the full model names."""
    words = [word for word in prompt.lower().split() if word != 'the']
    models = '_'.join(_safe(part.removeprefix('sg2-')) for part in str(policy).split('+'))
    tail = ('_%s_policy_%s' % (time.strftime('%y%m%d', time.localtime(when)), models))[:NAME_MAX - 10]  # room for the task
    return (_safe('_'.join(words))[:NAME_MAX - len(tail)].rstrip('-_') + tail).rstrip('-_')


def _meta(prompt, models, cameras):
    """The meta.json keys the demos' recorder takes from its profile, then what a policy episode adds."""
    words = prompt.split()
    streams = {name: {'topic': COMMAND_TOPIC % (side, raw), 'joints': list(SIDE_JOINTS[side])}
               for name, (side, raw) in ACTION_STREAMS.items()}
    return {'fields': {'action': words[0], 'target_location': ' '.join(w for w in words[1:] if w != 'the')},
            'robot': ROBOT, 'robot_type': ROBOT, 'fps': int(SAMPLE_HZ), 'camera_rotate': CAMERA_ROTATE, 'camera_size': CAMERA_SIZE,
            'leader_offsets': {name: '0' for name in GRIPPERS},  # the commands are follower values already
            'action_streams': streams, 'body_joints': BODY_JOINTS, 'source': 'policy', 'models': list(models), 'review': 'pending'}


class EpisodeRecorder:
    """One episode: made before the run (refuses what cannot be written), `sent` during it, `finish` after it.

    `io` gives start_raw(), raw_frames() -> {camera: (received, stamp, bytes)} and read_joints() -> {joint: rad}."""

    def __init__(self, io, prompt, policy, models, cameras, root=None):
        self.io, self.cameras = io, dict(cameras)
        self.root = Path(root or root_dir())
        core = teleop_module('recorder_core')
        if 'done' not in inspect.signature(core.EpisodeWriter.finish).parameters:
            raise EpisodeError('this robot_teleop cannot leave DONE out, update it: %s' % teleop_dir())
        self._pick = teleop_module('recorder_streams').pick
        writer = None
        try:
            io.start_raw()  # every camera has delivered a frame when this returns
            self._check_sources()
            raw = self.root / task_folder(prompt, policy, time.time()) / 'raw'
            writer = core.EpisodeWriter(Path(tempfile.gettempdir()) / STAGE_DIR, raw, prompt, meta=_meta(prompt, models, cameras),
                                        joint_names=JOINT_NAMES, cameras=self.cameras)
            probe = writer.tmp / '.probe'
            probe.write_bytes(b'ok')  # the folder exists but may still refuse files
            probe.unlink()
        except Exception as exc:  # noqa: BLE001  (any failure here must stop the run before the robot moves)
            if writer:
                writer.discard()
            raise EpisodeError('cannot record the episode: %s' % exc) from exc
        self.writer = writer
        self.saving = False  # True once `finish` has started to write the episode
        self._commands = []  # [(t, 16 values)]
        self._received = {}  # camera -> receipt time of the last frame written
        self._states = 0
        self._missed = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._sample, daemon=True)

    def _joints(self):
        """(state of the 16 columns, body values) now; None for a part the joint state does not have."""
        joints = self.io.read_joints()
        names, values = list(joints), list(joints.values())
        return self._pick(names, values, JOINT_NAMES), self._pick(names, values, BODY_JOINTS)

    def _check_sources(self):
        frames = self.io.raw_frames()
        magic = teleop_module('recorder_streams').JPEG_MAGIC
        for camera in self.cameras:
            if camera not in frames:
                raise EpisodeError('no frame from camera %s' % camera)
            if bytes(frames[camera][2][:2]) != magic:
                raise EpisodeError('camera %s does not send JPEG' % camera)
        if None in self._joints():
            raise EpisodeError('the joint state lacks an arm, lift or head joint')

    def start(self):
        self._thread.start()

    def _sample(self):
        period = 1.0 / SAMPLE_HZ
        tick = time.monotonic()
        while not self._stop.is_set():
            try:
                self.sample_once()
            except Exception:  # noqa: BLE001  (a missed sample must not end the recording; the count goes to meta.json)
                self._missed += 1
            tick = max(tick + period, time.monotonic())  # no burst after a slow sample
            self._stop.wait(tick - time.monotonic())

    def sample_once(self):
        for camera, (received, stamp, data) in self.io.raw_frames().items():
            if camera in self.cameras and self._received.get(camera) != received:  # each received frame once
                self.writer.add_image(camera, received, stamp, data)
                self._received[camera] = received
        state, body = self._joints()
        now = time.time()
        self.writer.add('body', now, body)
        self.writer.add('state', now, state)
        self._states += 1

    def sent(self, action):
        """One command that was just sent, cut to the joint limits as the publisher cuts it."""
        values = [min(max(float(v), JOINT_LIMITS[n][0]), JOINT_LIMITS[n][1]) for n, v in zip(JOINT_NAMES, action)]
        self._commands.append((time.time(), values))

    def _add_commands(self):
        held = None
        for t, command in self._commands:
            rows = [(t, command)]
            if held and t - HOLD_GAP_S > held[0]:
                rows.insert(0, (t - HOLD_GAP_S, held[1]))  # the command before stayed in force until now
            for at, values in rows:
                self.writer.add('action_leader_l', at, values[:8])
                self.writer.add('action_leader_r', at, values[8:])
            held = (t, command)

    def finish(self, label, **extra):
        """Stop sampling and start writing the episode (no DONE); returns the line for the skill's answer. Never raises."""
        self._stop.set()
        if self._thread.ident is not None:
            self._thread.join(timeout=5.0)
        try:
            if len(self._commands) < 2 or self._states < 2 or set(self.cameras) - set(self._received):
                self.writer.discard()
                return 'no episode saved (%d commands, %d states)' % (len(self._commands), self._states)
            self._add_commands()
            extra = {'actions_sent': len(self._commands), 'missed_samples': self._missed, **extra}
            _start_save(self.writer, self.root, label, extra)
        except Exception as exc:  # noqa: BLE001  (the run's own result must still be answered)
            return 'EPISODE NOT SAVED: %s (kept in %s)' % (exc, self.writer.stage)
        self.saving = True
        note = 'kept for training unless you answer No' if label == 'success' else 'not used for training unless you answer Yes'
        return 'episode is being saved (about half a minute), %s: %s' % (note, self.writer.final_dir / self.writer.name)


def _start_save(writer, root, label, extra):
    """Write the episode in a thread, then name it as the last one. A failure is printed and kept for `review`."""
    previous = _saving.get(root, (None, None))[0]
    box = {'use': None, 'closed': False}
    last = root / LAST_FILE

    def save():
        if previous:
            previous.join()  # saves end in the order of their runs
        try:
            last.unlink(missing_ok=True)  # the save before may just have named its own
            accepted = label == 'success'  # a run that succeeded needs no answer; `drop` still removes it
            final = writer.finish(label, extra=dict(extra, review='auto' if accepted else 'pending'), done=accepted)
            last.write_text(str(final.relative_to(root)) + '\n')
        except Exception as exc:  # noqa: BLE001  (nobody waits for this thread: keep the reason)
            with _lock:
                box['closed'] = True
            _failed[root] = 'the last episode was NOT saved: %s (frames kept in %s)' % (exc, writer.stage)
            print('vla episode: ' + _failed[root], flush=True)
        else:
            _failed.pop(root, None)
            with _lock:
                box['closed'] = True
            if not box['use']:
                print('vla episode saved (%s): %s' % ('accepted' if accepted else 'waiting for review', final), flush=True)
                return
            try:  # the person has answered already
                print('vla episode saved, %s: %s' % (box['use'], _apply(final, box['use'])), flush=True)
            except Exception as exc:  # noqa: BLE001
                _failed[root] = 'the episode was saved but "%s" was not applied: %s (%s)' % (box['use'], exc, final)
                print('vla episode: ' + _failed[root], flush=True)

    last.unlink(missing_ok=True)  # from now on an older episode must not be reviewed by mistake
    _failed.pop(root, None)
    # not a daemon: a process that ends waits until the episode is written
    thread = threading.Thread(target=save, name='vla-episode-save', daemon=False)
    thread.start()
    _saving[root] = (thread, box)


def last_episode(root=None):
    """The folder of the last recorded policy episode; EpisodeError when there is none or it was dropped."""
    root = Path(root or root_dir())
    try:
        relative = (root / LAST_FILE).read_text().strip()
    except OSError:
        raise EpisodeError('no policy episode was recorded in %s' % root) from None
    folder = root / relative
    if not (folder / 'meta.json').is_file():
        raise EpisodeError('the last recorded episode is gone (dropped already?): %s' % folder)
    return folder


def review(use, root=None):
    """good | correction: write meta review and DONE. drop: move the episode to trash/ next to raw/ (never deleted).

    Returns the folder, or None while the episode is still being written: the save applies the choice when it ends."""
    if use not in USES:
        raise EpisodeError('use must be %s, got %r' % (', '.join(USES), use))
    root = Path(root or root_dir())
    box = _saving.get(root, (None, None))[1]
    with _lock:
        if box and not box['closed']:
            box['use'] = use  # the last press wins
            return None
    if root in _failed:
        raise EpisodeError(_failed[root])
    return _apply(last_episode(root), use)


def _apply(folder, use):
    """Carry out the choice on a written episode; returns where the episode is now."""
    meta = json.loads((folder / 'meta.json').read_text())
    if meta.get('source') != 'policy':
        raise EpisodeError('not a policy episode: %s' % folder)
    if use == 'drop':
        task = folder.parents[2]  # <task>/raw/<day>/<ep>
        target = task / 'trash' / folder.parent.name / folder.name
        if target.exists():
            target = target.with_name('%s_%d' % (target.name, time.time_ns()))
        target.parent.mkdir(parents=True, exist_ok=True)
        meta['review'] = 'drop'
        (folder / 'meta.json').write_text(json.dumps(meta, indent=1, ensure_ascii=False))
        os.rename(folder, target)
        return target
    meta.update(review=use, label='success')  # the exporter takes `success` episodes
    (folder / 'meta.json').write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    (folder / 'DONE').write_text('%.3f\n' % time.time())
    return folder
