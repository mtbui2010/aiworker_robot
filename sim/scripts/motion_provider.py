"""The motion provider of the scene server: joint moves and straight-line tool moves of the simulated robot.

robot_body's HttpDoor calls it (without the door lock) for GET /joint_states, /tool_pose and POST /move_joints,
/move_cartesian; the physics thread calls tick() before every step. A move blocks, and is a success only when the
real joints (and, for a line, the tool) arrive. A move that needs a joint another move is using is refused ('busy').
On only with MOTION=1 (scene_server.py). Robot facts come from profile/<name>.yaml; no collision checking.
"""
import math
import threading
import time
from collections import namedtuple
from contextlib import contextmanager
from pathlib import Path

from robot_body.kinematics import IKError, linear_path
from robot_body.service.motion import MotionManager

SLIDE_KIND = 'prismatic'  # profile joint kind that is measured in metres
LIMIT_SLACK = 0.002       # rounding this close to a limit is accepted, more is bad input

# how close counts as "arrived" and how long a joint may take after its curve ends (profile hardware_facts.sim_motion)
MotionSettings = namedtuple('MotionSettings', [
    'joint_tolerance_rad', 'slide_tolerance_m', 'path_tolerance_rad', 'tool_tolerance_m', 'tool_tolerance_rad',
    'settle_s', 'slide_settle_s', 'path_step_m', 'tool_settled_m', 'tool_settle_s'])
MotionSettings.__new__.__defaults__ = (0.01, 0.003, 0.05, 0.01, 0.03, 3.0, 12.0, 0.01, 0.002, 1.0)


def _result(success, status, message, final):
    return {'success': success, 'status': status, 'message': message, 'final': final}


def _joints_above(model, body_name, own):
    """The joints below `body_name` in the tree that are not the arm's own (they move its tool: the lift)."""
    body, found = model.body(body_name).id, []
    while body > 0:  # 0 is the world
        first, count = int(model.body_jntadr[body]), int(model.body_jntnum[body])
        found += [model.joint(first + i).name for i in range(count)]
        body = int(model.body_parentid[body])
    return tuple(name for name in found if name not in own)


def build_provider(model, data, profile_path, **options):
    """A MotionProvider over a loaded MuJoCo model; every robot fact is read from the profile file."""
    from robot_body.kinematics import Chain
    from robot_body.profile import load_profile

    from aiworker_robot import profile as facts_file
    profile_path = Path(profile_path)
    robot = load_profile(profile_path)
    facts = facts_file.load(profile_path.stem, profile_path.parent)

    def fact(path):
        value = facts_file.value(facts, path)
        if value is None:  # never guess a tool frame or a tolerance
            raise ValueError('the profile does not state %s' % path)
        return value

    links = fact('tool_frame.link')
    chains, support = {}, {}
    for arm, link in links.items():
        # the arm's joints are those between its tool link and the first joint all arms share
        joints = _arm_joints(model, link, [model.body(other).id for name, other in links.items() if name != arm])
        chains[arm] = Chain(model, link, joints, fact('tool_frame.position_m'), fact('tool_frame.quaternion_xyzw'))
        support[arm] = _joints_above(model, link, joints)
    settings = MotionSettings(**{name: fact('sim_motion.%s' % name) for name in MotionSettings._fields})
    addresses = {name: int(model.joint(name).qposadr[0]) for name in robot.names()}
    actuators = {model.joint(int(model.actuator_trnid[i, 0])).name: i for i in range(model.nu)}

    def read_state():
        return {name: float(data.qpos[address]) for name, address in addresses.items()}

    def write_targets(targets):
        for name, value in targets.items():
            data.ctrl[actuators[name]] = value

    def read_commands():  # what the actuators are told right now, also the values set at load
        return {name: float(data.ctrl[actuators[name]]) for name in addresses if name in actuators}

    return MotionProvider(robot, chains, support, settings, read_state, write_targets,
                          read_commands=read_commands, **options)


def _arm_joints(model, link, other_links):
    """Joint names from the root to `link`, leaving out those that also move another arm."""
    def chain_of(body):
        names = []
        while body > 0:
            first, count = int(model.body_jntadr[body]), int(model.body_jntnum[body])
            names = [model.joint(first + i).name for i in range(count)] + names
            body = int(model.body_parentid[body])
        return names
    shared = {name for other in other_links for name in chain_of(other)}
    return [name for name in chain_of(model.body(link).id) if name not in shared]


class MotionProvider:
    """Thread safe: the door threads submit and wait, the physics thread ticks."""

    def __init__(self, profile, chains, support, settings, read_state, write_targets, stall_s=10.0,
                 read_commands=None):
        self._profile = profile
        self._chains = chains            # {arm: robot_body Chain}
        self._support = support          # {arm: joints below the arm that move its tool (the lift)}
        self._settings = settings
        self._read, self._write = read_state, write_targets  # called by the physics thread only
        self._read_commands = read_commands  # the same thread; None = the commands are not known
        self._commands = read_commands() if read_commands else None
        self._stall_s = stall_s          # wall seconds without a tick before a move gives up
        self._slides = {j.name for j in profile.joints if j.kind == SLIDE_KIND}
        # two managers because the slow lift needs longer to settle than the arms and grippers
        self._turns = MotionManager(profile, settle_s=settings.settle_s)
        self._lift = MotionManager(profile, settle_s=settings.slide_settle_s)
        self._claims = []                # (moving joints, joints that must stay still) of running moves
        self._claim_lock = threading.Lock()
        self._ticks, self._sim_s = 0, 0.0  # physics steps seen and the sim seconds they covered
        state = read_state()
        self._turns.observe(state)
        self._lift.observe(state)

    # ----- physics thread -----
    def tick(self, dt):
        """Advance the running moves by `dt` sim seconds and command their targets."""
        state = self._read()
        targets = self._turns.update(dt, state)
        targets.update(self._lift.update(dt, state))
        self._write(targets)
        if self._read_commands:
            self._commands = self._read_commands()  # a new dict each time, so readers need no lock
        self._ticks += 1
        self._sim_s += dt

    # ----- reads -----
    def joint_state(self):
        """{joint: position} as of the last tick."""
        names = self._profile.names()
        return dict(zip(names, self._turns.positions(names)))

    def joint_commands(self):
        """{joint: commanded target} of the joints no running move is using, or None when not known.

        A resting joint away from its command stopped short of it: something is in the way."""
        if self._commands is None:
            return None
        with self._claim_lock:
            busy = set().union(*(moving for moving, _ in self._claims))
        return {name: value for name, value in self._commands.items() if name not in busy}

    def _chain(self, arm):
        if arm not in self._chains:
            raise ValueError('unknown arm %r (known: %s)' % (arm, ', '.join(sorted(self._chains))))
        return self._chains[arm]

    def tool_pose(self, arm):
        position, quaternion = self._chain(arm).forward(self.joint_state())
        return {'position': list(position), 'quaternion': list(quaternion)}

    # ----- moves -----
    @contextmanager
    def _claim(self, moving, still=()):
        """Yield True while this move owns its joints, False when another move is using one of them."""
        claim = (frozenset(moving), frozenset(still))
        with self._claim_lock:
            clash = any(claim[0] & (other_moving | other_still) or claim[1] & other_moving
                        for other_moving, other_still in self._claims)
            if not clash:
                self._claims.append(claim)
        try:
            yield not clash
        finally:
            if not clash:
                with self._claim_lock:
                    self._claims.remove(claim)

    def _check_targets(self, targets):
        """Refuse what the robot cannot do: a clipped target would report success for another place."""
        if not targets:
            raise ValueError('targets is empty')
        limits = self._profile.limits()
        unknown = sorted(set(targets) - set(limits))
        if unknown:
            raise ValueError('unknown joint(s): %s' % ', '.join(unknown))
        for name, value in targets.items():
            low, high = limits[name]
            if not low - LIMIT_SLACK <= value <= high + LIMIT_SLACK:
                raise ValueError('%s: %g is outside its limits %g..%g' % (name, value, low, high))

    def move_joints(self, targets, speed_scale):
        self._check_targets(targets)
        with self._claim(targets) as free:
            if not free:
                return self._busy(targets)
            return self._run(targets, speed_scale, self._settings.joint_tolerance_rad)

    def _busy(self, joints):
        state = self.joint_state()
        return _result(False, 'busy', 'another move is using these joints; nothing was started',
                       {name: state[name] for name in joints})

    def _run(self, targets, speed_scale, tolerance):
        """One timed goal per joint kind; the result reports where the joints really are."""
        goals = []
        try:
            for manager, names, band in (
                    (self._turns, [n for n in targets if n not in self._slides], tolerance),
                    (self._lift, [n for n in targets if n in self._slides], self._settings.slide_tolerance_m)):
                if names:
                    goal = manager.submit(names, [targets[n] for n in names], speed_scale, band)
                    goals.append((manager, goal))
            return self._outcome(goals)
        finally:  # no goal outlives the claim on its joints; canceling a finished goal does nothing
            for manager, goal in goals:
                manager.cancel(goal)

    def _outcome(self, goals):
        """Wait for the submitted goals and put their results together."""
        failed, final = None, {}
        for _, goal in goals:
            if not self._wait(goal):
                return _result(False, 'aborted', 'the physics is not stepping; the move was canceled', {})
            final.update(goal.final)
            if goal.state != 'succeeded' and failed is None:
                failed = goal
        if failed is not None:
            return _result(False, failed.state, failed.message, final)
        return _result(True, 'succeeded', 'ok', final)

    def _wait(self, goal):
        """Block until the goal ends; False when the physics stopped ticking."""
        seen = self._ticks
        while not goal.done.wait(self._stall_s):
            if self._ticks == seen:
                return False
            seen = self._ticks
        return True

    def move_cartesian(self, arm, position, quaternion, speed_scale):
        """Move the tool on a straight line; the whole line is solved before anything moves."""
        chain = self._chain(arm)
        with self._claim(chain.joints, self._support[arm]) as free:
            if not free:
                return self._busy(chain.joints)
            state = self.joint_state()
            try:
                path = linear_path(chain, state, position, quaternion, step_m=self._settings.path_step_m)
            except IKError as error:
                return _result(False, 'unreachable', str(error), {n: state[n] for n in chain.joints})
            for index, waypoint in enumerate(path, 1):
                last = index == len(path)
                # loose on the way, tight at the end
                band = self._settings.joint_tolerance_rad if last else self._settings.path_tolerance_rad
                out = self._run(waypoint, speed_scale, band)
                if not out['success']:
                    out['message'] = 'stopped at waypoint %d/%d: %s' % (index, len(path), out['message'])
                    return out
            return self._arrived(arm, position, quaternion, out)

    def _tool_error(self, arm, position, quaternion):
        """(metres, radians) between the tool and the wanted pose."""
        pose = self.tool_pose(arm)
        norm = math.hypot(*quaternion)
        dot = abs(sum(a * b for a, b in zip(pose['quaternion'], quaternion))) / norm
        return math.dist(pose['position'], position), 2.0 * math.acos(min(1.0, dot))

    def _arrived(self, arm, position, quaternion, out):
        """Success only when the tool itself is at the target; it gets a moment to finish converging."""
        began, seen, checked = self._sim_s, self._ticks, time.monotonic()
        off, angle = self._tool_error(arm, position, quaternion)
        while off > self._settings.tool_settled_m and self._sim_s - began < self._settings.tool_settle_s:
            time.sleep(0.005)
            if self._ticks != seen:
                seen, checked = self._ticks, time.monotonic()
            elif time.monotonic() - checked > self._stall_s:  # the physics stopped: judge what is there
                break
            off, angle = self._tool_error(arm, position, quaternion)
        if off <= self._settings.tool_tolerance_m and angle <= self._settings.tool_tolerance_rad:
            return out
        return _result(False, 'aborted', 'tool not at the target: %.1f mm, %.3f rad off' % (off * 1000, angle),
                       out['final'])
