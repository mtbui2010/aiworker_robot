"""Put the `safe_motion` agent (robot_body's MotionAgent) where robot_agent's skills look: `node.agents`.

The node is made by robot_agent on its first ROS connection, often after the launcher ran: then `_get_ros_node` is
wrapped and the agent joins the node when it is made (the way sim_agent.py does it). Without a node the skills still
work: skills/_motion_client.motion() makes a client of its own.
"""
import os

from robot_body.skill.motion_agent import AGENT_NAME, MotionAgent


def put(node, client):
    """Add the agent unless the node has one; returns it."""
    if AGENT_NAME not in node.agents:  # never replace an agent that is already in place
        node.agents[AGENT_NAME] = MotionAgent(client)
    return node.agents[AGENT_NAME]


def attach(device_manager, client, ros=None):
    """Attach to the node that exists, and to the one made later when ROS is on.

    ros: is the agent run with ROS (default: ROBOT_AGENT_ROS is not off)."""
    if ros is None:
        ros = os.environ.get('ROBOT_AGENT_ROS', 'on').strip().lower() not in ('0', 'off', 'false', 'no')
    make_node = getattr(device_manager, '_get_ros_node', None)
    if ros and make_node is not None and not getattr(make_node, 'motion_wrapper', False):

        def get_ros_node_and_attach():
            node = make_node()
            try:  # a failure here must never keep the node from its caller
                put(node, client)
            except Exception as err:  # noqa: BLE001
                print('safe_motion agent not attached: %s: %s' % (type(err).__name__, err), flush=True)
            return node

        get_ros_node_and_attach.motion_wrapper = True  # a second attach must not wrap again
        device_manager._get_ros_node = get_ros_node_and_attach
    node = device_manager._ros_node  # read after the wrap: the load thread may have made it meanwhile
    if node is not None:
        put(node, client)
