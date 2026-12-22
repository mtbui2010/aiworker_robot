"""The RobotAdapter of aiworker_robot: the namemap shim over the manifest (see robot_agent docs/contract.md).

The hooks robot_agent calls on the robot's own service (the scene server): `estop` / `estop_clear` latch and
release the service's emergency stop, `body_capabilities` says what the robot behind it provides. A stopped run
needs no hook: the motion client (skills/_motion_client.py) watches it and sends POST /cancel.
"""
from pathlib import Path

from robot_agent.contract import Manifest, NamemapAdapter
from robot_body.skill.hooks import HOOK_TIMEOUT_S, RobotHooks

from robot_body.skill.client import ServiceError

from .. import guards
from ..skills._motion_client import make_client, motion
from . import real_pack, sage_namemap

guards.register()  # pack import: before robot_agent makes a connection that names a guard (serve.py registers too)

SAFETY_READ_S = 1.0  # the teleop bridge polls GET /safety about ten times a second while a function is on


class Adapter(RobotHooks, NamemapAdapter):
    def __init__(self):
        # manifest.yaml; with AIWORKER_REAL_ROBOT=1 also the safety skills of the real service (real_pack.py)
        path = Path(__file__).with_name('manifest.yaml')
        super().__init__(sage_namemap, Manifest.from_dict(real_pack.manifest_data(), source=str(path)))

    def hook_client(self):
        return make_client(read_timeout_s=HOOK_TIMEOUT_S)  # the same service the skills move

    def safety_status(self, node=None):
        """{armed, stops} of the service's GET /safety, for robot_agent's teleop bridge (it switches a teleop function off on a Disarm
        or a Stop, which the service cannot do: the functions publish to the controllers). {} = not known (a scene server without
        /safety, or no answer)."""
        try:
            reply = motion(node, read_timeout_s=SAFETY_READ_S).fetch('/safety', None, ('armed',))  # short: it is polled
        except ServiceError:
            return {}
        return {key: reply[key] for key in ('armed', 'stops') if key in reply}
