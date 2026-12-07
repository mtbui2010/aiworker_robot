"""The device agents of the Map tab's Sim bar: robot_agent's `POST /agent/<name>/send` finds them in `dm._ros_node.agents`.

robot_agent answers a send only from that table (http connections are not in it), so this robot puts two agents there, the way
kcare_robot/house_agents.py does for its sim: `sim_command` sends the bar's message to the scene server (POST /sim/command,
aiworker_robot/sim_command.py) and `sim_pose` reads the robot's pose from its `state` (GET /agent/sim_pose/get, read only).
With ROS they join the real node's agents (when robot_agent makes that node, see `attach`); without ROS (ROBOT_AGENT_ROS=off, the http cameras) a small stand-in node holds them.
AIWORKER_SIM_BAR=off leaves the agent as it was. Needs no robot_agent import: robot_agent only calls these methods.
"""
import json
import math
import os
import time
import urllib.error
import urllib.request

from aiworker_robot.configs import tasks

READ_TIMEOUT_S = 15.0  # a reset is a few ms of physics; this is for a scene server that is busy or gone
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # the scene server is on this machine: no proxy


def _ask(url, body):
    """POST `body` as JSON to `url` -> the JSON answer; OSError / ValueError with the server's own words."""
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    try:
        with _OPENER.open(request, timeout=READ_TIMEOUT_S) as reply:
            return json.loads(reply.read())
    except urllib.error.HTTPError as err:  # the answer is a refusal with a JSON body: say it
        raise OSError('HTTP %d %s' % (err.code, err.read()[:200].decode(errors='replace'))) from err


class SimCommandAgent:
    """A service client: `.send({'cmd': ...})` asks the scene server and returns its answer with `isdone` = `ok`."""

    conn_type = 'client_service'  # robot_agent treats it like a ROS service client (e-stop refuses it, cancel is asked)

    def __init__(self, scene_url):
        self.url = scene_url.rstrip('/') + '/sim/command'
        self.agent_name = tasks.SIM_AGENT
        self.rev_data = self.rev_time = self.rev_period = None  # what a ROS agent keeps; nothing reads them here
        self.rev_seq = 0
        self.connected = True

    def send(self, data=None, **kwargs):
        """The scene server's answer; a failure is `isdone` False with a message, never a raise."""
        try:
            answer = _ask(self.url, dict(data or {}))
        except (OSError, ValueError) as err:
            answer = {'ok': False, 'msg': f'{self.agent_name}: the scene server did not answer: {err}'}
        answer['isdone'] = bool(answer.get('ok'))  # robot_agent reads isdone
        self.rev_data, self.rev_time, self.rev_seq = answer, time.time(), self.rev_seq + 1
        return answer

    def get(self, data=None, **kwargs):
        """The scene's state (a read for the poll that must not count as a new command)."""
        return self.send({'cmd': 'state'})

    def cancel(self):
        """Nothing in flight to cancel: a command is a few milliseconds."""
        return False


class SimPoseAgent(SimCommandAgent):
    """The robot's pose in the world as a ROS PoseStamped's fields (`pose.position`, `pose.orientation`): the Map tab's marker."""

    conn_type = 'sub'  # a read: the e-stop does not refuse it

    def __init__(self, scene_url):
        super().__init__(scene_url)
        self.agent_name = tasks.POSE_AGENT

    def get(self, data=None, **kwargs):
        state = super().get()
        robot = state.get('robot')
        if not robot:
            return {'isdone': False, 'msg': state.get('msg') or 'the scene server gives no robot pose'}
        yaw = math.radians(robot['yaw_deg'])  # a rotation about the vertical axis only
        x, y, z = robot['pos']
        return {'pose': {'position': {'x': x, 'y': y, 'z': z},
                         'orientation': {'x': 0.0, 'y': 0.0, 'z': math.sin(yaw / 2), 'w': math.cos(yaw / 2)}},
                'isdone': True}

    def send(self, data=None, **kwargs):
        if (data or {}).get('cmd') == 'state' or not data:  # only the read goes through
            return super().send(data or {'cmd': 'state'})
        return {'isdone': False, 'msg': 'read-only pose agent'}


class SimNode:
    """What robot_agent asks of a node when there is no ROS: the agents and the cancel hooks (nothing to cancel)."""

    no_hardware = True  # the emergency stop has no ROS goal or controller to stop: the scene server latches itself

    def __init__(self):
        self.agents = {}
        self._hooks = []

    def add_cancel_hook(self, hook):
        self._hooks.append(hook)

    def clear_cancel(self):
        return None

    def cancel_all(self):
        errors = {}
        for hook in list(self._hooks):  # one broken hook must not keep the others from running
            try:
                hook()
            except Exception as err:  # noqa: BLE001
                errors[getattr(hook, '__name__', 'cancel_hook')] = str(err)
        return {'cancelled': [], 'errors': errors}

    def stop(self):
        return None


def attached_line(url):
    """The one line that says the Sim bar's agents are in place (the early and the late attach print the same)."""
    names = ', '.join(sorted((tasks.SIM_AGENT, tasks.POSE_AGENT)))  # only ours, not the cameras that share the node
    return 'Sim bar agents %s -> %s/sim/command' % (names, url.rstrip('/'))


def _put_agents(node, scene_url):
    """Add the two agents to `node.agents` unless they are there; True when this call added them."""
    added = False
    for agent_class, name in ((SimCommandAgent, tasks.SIM_AGENT), (SimPoseAgent, tasks.POSE_AGENT)):
        if name not in node.agents:  # never replace an agent that is already in place
            node.agents[name] = agent_class(scene_url)
            added = True
    return added


def _attach_when_node_is_made(device_manager, scene_url):
    """robot_agent makes its ROS node lazily (first ROS connection): wrap `_get_ros_node` once so the agents join it then.
    False when the manager has no such method (nothing to wrap)."""
    make_node = getattr(device_manager, '_get_ros_node', None)
    if make_node is None:
        return False
    if getattr(make_node, 'sim_bar_wrapper', False):  # a second attach must not wrap again
        return True

    def get_ros_node_and_attach():
        node = make_node()
        try:  # the agents are an extra: a failure here must never keep the real node from its caller
            if _put_agents(node, scene_url):
                print(attached_line(scene_url), flush=True)
        except Exception as err:  # noqa: BLE001
            print('Sim bar agents not attached: %s: %s' % (type(err).__name__, err), flush=True)
        return node

    get_ros_node_and_attach.sim_bar_wrapper = True  # the mark `attach` looks for
    device_manager._get_ros_node = get_ros_node_and_attach
    return True


def attach(device_manager, scene_url, ros=None, enabled=None):
    """Put the Sim bar's agents where robot_agent looks; the node they went to, or None when nothing was done (it says why).

    ros: is the agent run with ROS (default: ROBOT_AGENT_ROS is not off). With ROS the node is made by robot_agent on its first
    ROS connection, usually after this call (it loads its saved connections in a thread): `_get_ros_node` is then wrapped and
    the agents join the node when it is made. Without ROS a SimNode is made. enabled: default AIWORKER_SIM_BAR is not off."""
    if enabled is None:
        enabled = os.environ.get('AIWORKER_SIM_BAR', 'on').strip().lower() not in ('0', 'off', 'false', 'no')
    if ros is None:
        ros = os.environ.get('ROBOT_AGENT_ROS', 'on').strip().lower() not in ('0', 'off', 'false', 'no')
    if not enabled:
        print('Sim bar agents not attached: AIWORKER_SIM_BAR is off', flush=True)
        return None
    if device_manager._ros_node is None and ros:
        if not _attach_when_node_is_made(device_manager, scene_url):
            print('Sim bar agents not attached: ROS is on, there is no ROS node yet and the device manager has no '
                  '_get_ros_node to wait for', flush=True)
            return None
        if device_manager._ros_node is None:  # still none after the wrap: it comes with the first ROS connection
            print('Sim bar agents not attached yet: they join when the ROS node is made (first ROS connection)', flush=True)
            return None
    node = device_manager._ros_node  # read again: the load thread may have made the node while the wrapper was set
    if node is None:
        node = device_manager._ros_node = SimNode()  # no ROS: the stand-in node
    _put_agents(node, scene_url)
    return node
