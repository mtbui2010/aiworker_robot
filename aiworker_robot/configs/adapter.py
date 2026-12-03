"""The RobotAdapter of aiworker_robot: the namemap shim over the manifest (see robot_agent docs/contract.md).

The hooks robot_agent calls on the robot's own service (the scene server): `estop` / `estop_clear` latch and
release the service's emergency stop, `body_capabilities` says what the robot behind it provides. There is no
hook for a stopped run: robot_agent has none, so a running motion ends only at its own end or by the estop.
"""
from pathlib import Path

from robot_agent.contract import Manifest, NamemapAdapter

from ..skills._motion_client import MotionClient, MotionError
from . import sage_namemap

HOOK_HTTP_TIMEOUT_S = 4  # below robot_agent's own wait for a hook (5 s)


class Adapter(NamemapAdapter):
    def __init__(self):
        super().__init__(sage_namemap, Manifest.from_yaml(Path(__file__).with_name('manifest.yaml')))

    def estop(self, node=None):
        return self._call(lambda client: client.estop())

    def estop_clear(self, node=None):
        return self._call(lambda client: client.estop_clear())

    def body_capabilities(self, node=None):
        """{backend, provides, unsupported} of the running service; {} when it cannot be asked."""
        try:
            client = MotionClient(read_timeout_s=HOOK_HTTP_TIMEOUT_S)
            capabilities = client.capabilities()
            return {'backend': capabilities['backend'], 'provides': capabilities['provides'],
                    'unsupported': client.health()['unsupported']}
        except MotionError:
            return {}

    @staticmethod
    def _call(ask):
        """One stop or clear as the legacy result robot_agent reads."""
        try:
            reply = ask(MotionClient(read_timeout_s=HOOK_HTTP_TIMEOUT_S))
        except MotionError as exc:
            return {'isdone': False, 'code': 'hw_fault', 'msg': str(exc)}
        done = {'isdone': reply['success'], 'msg': reply['message']}
        return done if reply['success'] else dict(done, code=reply['code'] or 'hw_fault')
