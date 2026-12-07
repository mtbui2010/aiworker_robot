"""`sim_command` of the AI Worker's sim: what the dashboard's Map tab "Sim" bar asks of the simulation (docs/sim_bar.md).

Same message shape as kcare's /sim/command ({"cmd": ...} -> {"ok", "msg", ...}); only `state` and `reset` exist here (phase G1).
The scenes (load / save / delete) and the object editing (move / add / remove / apply) are refused by name, and `state`
says so in `caps` so the bar can leave those buttons out. A reset is refused while a motion runs or the e-stop is latched.
Decisions only: the driver (aiworker_robot/mujoco_driver.py) moves the bodies; nothing here imports MuJoCo.
"""
import math

# what this sim cannot do; the dashboard reads it (a key that is absent means "can": kcare's sim has all four)
CAPS = {'drawers': False, 'furniture': False, 'scenes': False, 'edit_objects': False}
RESET_WHAT = ('objects', 'scene', 'all')  # `scene` = objects + drawers closed; this scene has no drawers
# an object counts as moved when it is this far (m) from its start along the bench, or this far up or down. The height
# tolerance lets an item settle: the cube starts 2 cm above the bench (sim/scenes/workbench_pick_place.xml:23) and falls onto it.
# assumed: our choice, not measured
MOVED_XY_M, MOVED_Z_M = 0.005, 0.03
PREFIX = 'pick_'  # scene convention (sim/scripts/scene_loader.py): a body named pick_<name> is an item called <name>


def _round(values, digits=4):
    """A list of numbers as plain rounded floats (JSON, and no noise below 0.1 mm)."""
    return [round(float(v), digits) for v in values]


def _yaw_deg(quat):
    """Rotation about the vertical axis in degrees, of a (w, x, y, z) quaternion."""
    w, x, y, z = quat
    return math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


def _moved(item):
    """Is this object away from its start (position only: a turn on the spot is not seen)?"""
    (x, y, z), (x0, y0, z0) = item['pos'], item['start_pos']
    return math.hypot(x - x0, y - y0) > MOVED_XY_M or abs(z - z0) > MOVED_Z_M


def _entry(item):
    """One object as the Sim bar lists it: {body, name, pos, quat, yaw_deg, moved, ...} (kcare's keys)."""
    body = item['body']
    return {'body': body, 'name': body[len(PREFIX):] if body.startswith(PREFIX) else body,
            'ycb': None, 'surface': None,  # no object catalog and no surface lookup in this sim
            'pos': _round(item['pos']), 'quat': _round(item['quat']), 'yaw_deg': round(_yaw_deg(item['quat']), 1),
            'moved': _moved(item), 'spec': None}


class SimCommands:
    """The commands of one running sim: `api` = its RobotAPI (busy parts, e-stop), `driver` = what moves the bodies."""

    def __init__(self, api, driver, scene, spots=()):
        self.api, self.driver, self.scene, self.spots = api, driver, scene, list(spots)

    def handle(self, command):
        """One message -> its answer; never raises for a bad message."""
        name = command.get('cmd') if isinstance(command, dict) else None
        if name == 'state':
            return self.state()
        if name == 'reset':
            return self.reset(command.get('what') or 'objects')
        return {'ok': False, 'msg': f'unsupported: {name} (G2/G3 not implemented)'}

    # ----- state -----
    def state(self):
        """The scene as the live sim has it. Keys as kcare's `state`, the ones this sim cannot fill are empty."""
        read = getattr(self.driver, 'object_poses', None)
        items = read() if read else []  # a driver without free bodies has no objects to show
        objects = [_entry(item) for item in items]
        robot = getattr(self.driver, 'robot_pose', None)
        return {'ok': True, 'scene': self.scene, 'dirty': any(o['moved'] for o in objects), 'scene_def': {},
                'scenes': [], 'objects': objects, 'furniture': {}, 'catalog': {}, 'spots': list(self.spots),
                'robot': robot() if robot else None, 'caps': dict(CAPS)}

    # ----- reset -----
    def reset(self, what):
        """Objects back at their start (`objects`, `scene`); `all` also takes the robot home and releases what it holds."""
        if what not in RESET_WHAT:
            return {'ok': False, 'msg': f'unknown reset {what!r}: use one of {", ".join(RESET_WHAT)}'}
        refusal = self._why_not()
        if refusal:
            return {'ok': False, 'msg': 'not reset: ' + refusal}
        if what == 'all':
            return self._reset_all()
        restore = getattr(self.driver, 'restore_objects', None)
        if restore is None:
            return {'ok': False, 'msg': 'this backend cannot put the objects back'}
        names = restore()
        return {'ok': True, 'what': what, 'msg': f'{len(names)} objects back at their start' + (
            ' (this scene has no drawers)' if what == 'scene' else ''), 'objects': list(names)}

    def _reset_all(self):
        """The robot at its home pose, the hands open (nothing held), every object at its start."""
        restore = getattr(self.driver, 'restore_all', None)
        if restore is None:
            return {'ok': False, 'msg': 'this backend cannot put the robot back'}
        restore()
        return {'ok': True, 'what': 'all', 'msg': 'robot at its home pose, hands open, objects at their start'}

    def _why_not(self):
        """Why a reset must wait ('' when it may go): a running command uses the robot, or the e-stop is latched."""
        if self.api.health().get('estopped'):
            return 'the emergency stop is latched; clear it first'
        busy = sorted(self.api.busy_parts())
        if busy:
            return 'a motion is running (' + ', '.join(busy) + '); wait for it or press Stop'
        return ''
